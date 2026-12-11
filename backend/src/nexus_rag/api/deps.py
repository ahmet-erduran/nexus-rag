"""Request dependencies."""

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated, Literal

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from nexus_rag.container import Container
from nexus_rag.db.models import User
from nexus_rag.errors import AuthenticationError, RateLimitedError
from nexus_rag.security.tokens import decode_access_token

_bearer = HTTPBearer(auto_error=False)
Bucket = Literal["auth", "chat", "retrieve", "upload", "default"]


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


ContainerDep = Annotated[Container, Depends(get_container)]


async def get_session(container: ContainerDep) -> AsyncIterator[AsyncSession]:
    """A session without automatic commit. Handlers that write must commit explicitly."""
    async with container.sessions() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def client_ip(request: Request, container: Container) -> str:
    if container.settings.trust_proxy_headers:
        # The bundled nginx overwrites this header with the peer address.
        forwarded = request.headers.get("x-real-ip")
        if forwarded:
            return forwarded
    return request.client.host if request.client else "unknown"


async def enforce_limit(container: Container, bucket: Bucket, subject: str) -> None:
    if not container.settings.rate_limit_enabled:
        return
    limit: int = getattr(container.settings, f"rate_limit_{bucket}")
    retry_after = await container.limiter.hit(f"{bucket}:{subject}", limit)
    if retry_after:
        raise RateLimitedError(
            f"Too many requests. Try again in {retry_after} seconds",
            headers={"Retry-After": str(retry_after)},
        )


async def current_user(
    container: ContainerDep,
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise AuthenticationError("Sign in to continue", headers={"WWW-Authenticate": "Bearer"})
    secret = container.settings.secret_key.get_secret_value()
    user = await session.get(User, decode_access_token(credentials.credentials, secret))
    # Checked on every request so that deactivation takes effect immediately.
    if user is None or not user.is_active:
        raise AuthenticationError("This account is not active")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def limited(bucket: Bucket) -> Callable[[ContainerDep, CurrentUser], Awaitable[uuid.UUID]]:
    """Authenticate, apply a per-user rate limit and return the user id."""

    async def dependency(container: ContainerDep, user: CurrentUser) -> uuid.UUID:
        await enforce_limit(container, bucket, str(user.id))
        return user.id

    return dependency


UserId = Annotated[uuid.UUID, Depends(limited("default"))]
ChatUserId = Annotated[uuid.UUID, Depends(limited("chat"))]
RetrieveUserId = Annotated[uuid.UUID, Depends(limited("retrieve"))]
UploadUserId = Annotated[uuid.UUID, Depends(limited("upload"))]
