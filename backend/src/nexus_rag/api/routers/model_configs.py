"""Language model configurations. Each belongs to one user."""

import time
import uuid

from fastapi import APIRouter, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from nexus_rag.api.deps import ChatUserId, ContainerDep, SessionDep, UserId
from nexus_rag.api.schemas import (
    ModelConfigBase,
    ModelConfigCreate,
    ModelConfigResponse,
    ModelConfigUpdate,
    ModelTestResponse,
)
from nexus_rag.container import Container
from nexus_rag.db.models import ProviderConfig
from nexus_rag.errors import ConflictError, ProviderError, ValidationFailedError
from nexus_rag.generation.providers import create_provider
from nexus_rag.generation.types import ChatMessage
from nexus_rag.security.ssrf import assert_safe_url
from nexus_rag.services.model_configs import owned_config, to_spec

router = APIRouter(prefix="/model-configs", tags=["model configurations"])


def _response(config: ProviderConfig) -> ModelConfigResponse:
    fields = {
        name: getattr(config, name)
        for name in ModelConfigResponse.model_fields
        if name != "has_api_key"
    }
    return ModelConfigResponse(**fields, has_api_key=config.api_key_encrypted is not None)


async def _apply(
    session: AsyncSession, container: Container, config: ProviderConfig, body: ModelConfigBase
) -> None:
    base_url = body.base_url.strip().rstrip("/") if body.base_url else None
    if base_url:
        await assert_safe_url(base_url, container.settings.llm_private_hosts)
    elif body.provider == "ollama":
        raise ValidationFailedError("Ollama needs a base URL, such as http://ollama:11434")
    for name in (
        "name", "provider", "model", "temperature", "max_output_tokens",
        "input_price", "output_price", "is_default",
    ):  # fmt: skip
        setattr(config, name, getattr(body, name))
    config.base_url = base_url
    if body.is_default:
        await session.execute(
            update(ProviderConfig)
            .where(ProviderConfig.user_id == config.user_id, ProviderConfig.id != config.id)
            .values(is_default=False)
        )


async def _commit(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        raise ConflictError("A configuration with this name already exists") from exc


@router.get("")
async def list_configs(user_id: UserId, session: SessionDep) -> list[ModelConfigResponse]:
    rows = await session.scalars(
        select(ProviderConfig)
        .where(ProviderConfig.user_id == user_id)
        .order_by(ProviderConfig.name)
    )
    return [_response(row) for row in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_config(
    body: ModelConfigCreate, user_id: UserId, session: SessionDep, container: ContainerDep
) -> ModelConfigResponse:
    config = ProviderConfig(id=uuid.uuid4(), user_id=user_id)
    await _apply(session, container, config, body)
    if body.api_key and (key := body.api_key.get_secret_value().strip()):
        config.api_key_encrypted = container.cipher.encrypt(key)
    session.add(config)
    await _commit(session)
    return _response(config)


@router.put("/{config_id}")
async def update_config(
    config_id: uuid.UUID,
    body: ModelConfigUpdate,
    user_id: UserId,
    session: SessionDep,
    container: ContainerDep,
) -> ModelConfigResponse:
    config = await owned_config(session, user_id, config_id)
    previous = (config.provider, config.base_url)
    await _apply(session, container, config, body)
    if body.api_key is not None:
        key = body.api_key.get_secret_value().strip()
        config.api_key_encrypted = container.cipher.encrypt(key) if key else None
    elif previous != (config.provider, config.base_url):
        # Never forward a stored key to a different destination than it was entered for.
        config.api_key_encrypted = None
    await _commit(session)
    return _response(config)


@router.delete("/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_config(config_id: uuid.UUID, user_id: UserId, session: SessionDep) -> None:
    await session.delete(await owned_config(session, user_id, config_id))
    await session.commit()


@router.post("/{config_id}/test")
async def test_config(
    config_id: uuid.UUID, user_id: ChatUserId, session: SessionDep, container: ContainerDep
) -> ModelTestResponse:
    """Send a minimal request to check the key, the address and the model name."""
    spec = to_spec(await owned_config(session, user_id, config_id), container.cipher)
    await session.close()
    started = time.perf_counter()
    try:
        if spec.base_url:
            await assert_safe_url(spec.base_url, container.settings.llm_private_hosts)
        provider = create_provider(spec.provider, container.settings)
        messages = [ChatMessage("user", "Reply with the word OK.")]
        async for _ in provider.stream("You are a connection test.", messages, spec):
            pass
    except (ProviderError, ValidationFailedError) as exc:
        return ModelTestResponse(ok=False, message=exc.message)
    latency = (time.perf_counter() - started) * 1000
    return ModelTestResponse(ok=True, message="The model responded", latency_ms=latency)
