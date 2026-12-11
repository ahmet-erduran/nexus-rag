"""Encryption at rest for provider credentials."""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from nexus_rag.config import Settings
from nexus_rag.errors import NexusError


class CredentialCipher:
    """Encrypts with the first key and decrypts with any, which allows rotation."""

    def __init__(self, keys: list[str]) -> None:
        self._fernet = MultiFernet([Fernet(key) for key in keys])

    @classmethod
    def from_settings(cls, settings: Settings) -> "CredentialCipher":
        configured = settings.encryption_keys.get_secret_value()
        keys = [key.strip() for key in configured.split(",") if key.strip()]
        if not keys:
            # Development only: production settings refuse an empty key list.
            digest = hashlib.sha256(settings.secret_key.get_secret_value().encode()).digest()
            keys = [base64.urlsafe_b64encode(digest).decode()]
        return cls(keys)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode()).decode()
        except InvalidToken as exc:
            raise NexusError("Stored credential cannot be decrypted; re-enter the API key") from exc
