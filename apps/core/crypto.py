"""Fernet-based encryption for secrets stored in the database."""

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models


def _fernet() -> Fernet:
    key = settings.FIELD_ENCRYPTION_KEY
    if not key:
        raise RuntimeError("FIELD_ENCRYPTION_KEY is empty")
    return Fernet(key.encode())


class EncryptedTextField(models.TextField):
    """Stores ciphertext in the DB, exposes plaintext in Python."""

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if not value:
            return value
        return _fernet().encrypt(value.encode()).decode()

    def from_db_value(self, value, expression, connection):
        if not value:
            return value
        try:
            return _fernet().decrypt(value.encode()).decode()
        except InvalidToken as exc:
            raise ValueError("cannot decrypt secret: wrong FIELD_ENCRYPTION_KEY?") from exc


def mask(secret: str) -> str:
    """AIza...wXyZ -> 'AIza…yZ' (never return the full secret to the UI)."""
    if not secret:
        return ""
    if len(secret) <= 8:
        return "•" * len(secret)
    return f"{secret[:4]}…{secret[-2:]}"
