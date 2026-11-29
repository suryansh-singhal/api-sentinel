"""Symmetric encryption for secrets stored in the database (e.g. request headers)."""

from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class DecryptionError(Exception):
    """Stored ciphertext could not be decrypted (wrong key or corrupted data)."""


class SecretBox:
    def __init__(self, key: bytes) -> None:
        self._fernet = Fernet(key)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeError) as exc:
            raise DecryptionError("Unable to decrypt stored value") from exc


@lru_cache
def get_secret_box() -> SecretBox:
    return SecretBox(get_settings().encryption_secret())
