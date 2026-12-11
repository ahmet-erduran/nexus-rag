"""Resolves which language model a user's question goes to."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from nexus_rag.db.models import ProviderConfig
from nexus_rag.errors import NotFoundError
from nexus_rag.generation.types import ModelSpec, ProviderKind
from nexus_rag.security.crypto import CredentialCipher

EXTRACTIVE_SPEC = ModelSpec(ProviderKind.EXTRACTIVE, "extractive")


def to_spec(config: ProviderConfig, cipher: CredentialCipher) -> ModelSpec:
    return ModelSpec(
        provider=ProviderKind(config.provider),
        model=config.model,
        base_url=config.base_url,
        api_key=cipher.decrypt(config.api_key_encrypted) if config.api_key_encrypted else None,
        temperature=config.temperature,
        max_output_tokens=config.max_output_tokens,
        input_price=config.input_price,
        output_price=config.output_price,
    )


async def owned_config(
    session: AsyncSession, user_id: uuid.UUID, config_id: uuid.UUID
) -> ProviderConfig:
    config = await session.scalar(
        select(ProviderConfig).where(
            ProviderConfig.id == config_id, ProviderConfig.user_id == user_id
        )
    )
    if config is None:
        raise NotFoundError("Model configuration not found")
    return config


async def resolve_spec(
    session: AsyncSession,
    user_id: uuid.UUID,
    cipher: CredentialCipher,
    config_id: uuid.UUID | None,
) -> ModelSpec:
    """The requested configuration, else the user's default, else extractive answers."""
    if config_id is not None:
        return to_spec(await owned_config(session, user_id, config_id), cipher)
    default = await session.scalar(
        select(ProviderConfig).where(
            ProviderConfig.user_id == user_id, ProviderConfig.is_default.is_(True)
        )
    )
    return to_spec(default, cipher) if default else EXTRACTIVE_SPEC
