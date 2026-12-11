"""Registration, login and token rotation.

The access token is returned in the body and kept in memory by the client. The refresh token
is an HttpOnly, SameSite=Strict cookie limited to this path, so scripts cannot read it and
other sites cannot trigger its use.
"""

import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response, status
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from nexus_rag.api.deps import ContainerDep, CurrentUser, SessionDep, client_ip, enforce_limit
from nexus_rag.api.schemas import LoginRequest, RegisterRequest, SessionResponse, UserResponse
from nexus_rag.container import Container
from nexus_rag.db.base import utcnow
from nexus_rag.db.models import RefreshToken, User
from nexus_rag.errors import AuthenticationError, ConflictError, PermissionDeniedError
from nexus_rag.logging import get_logger
from nexus_rag.security.passwords import hash_password, needs_rehash, verify_password
from nexus_rag.security.tokens import create_access_token, hash_refresh_token, new_refresh_token

log = get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE = "nexus_refresh"
COOKIE_PATH = "/api/v1/auth"
RefreshCookie = Annotated[str | None, Cookie(alias=COOKIE)]


async def _issue(
    container: Container,
    session: AsyncSession,
    response: Response,
    user: User,
    family_id: uuid.UUID | None = None,
) -> SessionResponse:
    settings = container.settings
    token = new_refresh_token()
    lifetime = timedelta(days=settings.refresh_token_days)
    session.add(
        RefreshToken(
            user_id=user.id,
            family_id=family_id or uuid.uuid4(),
            token_hash=hash_refresh_token(token),
            expires_at=utcnow() + lifetime,
        )
    )
    await session.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        path=COOKIE_PATH,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="strict",
    )
    minutes = settings.access_token_minutes
    secret = settings.secret_key.get_secret_value()
    return SessionResponse(
        access_token=create_access_token(user.id, secret, minutes),
        expires_in=minutes * 60,
        user=UserResponse.model_validate(user),
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    container: ContainerDep,
    session: SessionDep,
) -> SessionResponse:
    await enforce_limit(container, "auth", f"ip:{client_ip(request, container)}")
    if not container.settings.allow_registration:
        raise PermissionDeniedError("Registration is disabled on this server")
    user = User(
        email=body.email.lower(),
        display_name=body.display_name,
        password_hash=hash_password(body.password.get_secret_value()),
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise ConflictError("An account with this e-mail already exists") from exc
    return await _issue(container, session, response, user)


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    container: ContainerDep,
    session: SessionDep,
) -> SessionResponse:
    email = body.email.lower()
    # Two keys: one address trying many accounts, and many addresses trying one account.
    await enforce_limit(container, "auth", f"ip:{client_ip(request, container)}")
    await enforce_limit(container, "auth", f"email:{email}")
    user = await session.scalar(select(User).where(User.email == email))
    password = body.password.get_secret_value()
    if not verify_password(password, user.password_hash if user else None):
        raise AuthenticationError("Wrong e-mail or password")
    if user is None or not user.is_active:
        raise AuthenticationError("Wrong e-mail or password")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    await session.execute(
        delete(RefreshToken).where(
            RefreshToken.user_id == user.id, RefreshToken.expires_at < utcnow()
        )
    )
    return await _issue(container, session, response, user)


@router.post("/refresh")
async def refresh(
    request: Request,
    response: Response,
    container: ContainerDep,
    session: SessionDep,
    token: RefreshCookie = None,
) -> SessionResponse:
    """Exchange the refresh token for a new pair. Each token works once."""
    await enforce_limit(container, "default", f"ip:{client_ip(request, container)}")
    if token is None:
        raise AuthenticationError("Sign in to continue")
    stored = await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(token))
        .with_for_update()
    )
    if stored is None or stored.expires_at <= utcnow():
        raise AuthenticationError("The session has expired")
    if stored.revoked_at is not None:
        # A rotated token came back: it was copied. End every session descending from it.
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == stored.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        await session.commit()
        log.warning("refresh_token_reuse", user_id=str(stored.user_id))
        raise AuthenticationError("The session has expired")
    user = await session.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("This account is not active")
    stored.revoked_at = utcnow()
    return await _issue(container, session, response, user, stored.family_id)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response, container: ContainerDep, session: SessionDep, token: RefreshCookie = None
) -> None:
    if token is not None:
        family = (
            select(RefreshToken.family_id)
            .where(RefreshToken.token_hash == hash_refresh_token(token))
            .scalar_subquery()
        )
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        await session.commit()
    response.delete_cookie(
        COOKIE,
        path=COOKIE_PATH,
        secure=container.settings.cookie_secure,
        httponly=True,
        samesite="strict",
    )


@router.get("/me")
async def me(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)
