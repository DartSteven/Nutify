"""Encryption of the credentials stored in single database columns."""

from __future__ import annotations

import base64
import os
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from flask import current_app, has_app_context

from core.logger import database_logger as logger


@lru_cache(maxsize=4)
def _derive(secret: bytes) -> Fernet:
    # Deriving the key is slow on purpose, so it is done once per process.
    # The salt and the iterations must not change: stored values depend on them.
    derivation = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=b'fixed-salt', iterations=100000)
    return Fernet(base64.urlsafe_b64encode(derivation.derive(secret)))


def get_field_cipher() -> Fernet:
    """Return the cipher of this installation, derived from SECRET_KEY."""
    secret = current_app.config.get('SECRET_KEY') if has_app_context() else os.getenv('SECRET_KEY')
    if not secret:
        raise RuntimeError('SECRET_KEY is not available: credentials cannot be encrypted or read')
    return _derive(secret if isinstance(secret, bytes) else str(secret).encode())


def encrypted_property(column: str, label: str) -> property:
    """Return a property that encrypts what it stores in a binary column.

    A value that cannot be decrypted, because SECRET_KEY changed, reads as None.
    """
    def read(self):
        stored = getattr(self, column)
        if stored is None:
            return None
        try:
            return get_field_cipher().decrypt(stored).decode()
        except (InvalidToken, RuntimeError, UnicodeDecodeError) as error:
            logger.error(
                "Cannot decrypt %s of %s id %s (%s). If SECRET_KEY changed, enter the value again.",
                label, self.__tablename__, self.id, type(error).__name__)
            return None

    def write(self, value):
        setattr(self, column, None if value is None else get_field_cipher().encrypt(str(value).encode()))

    return property(read, write, doc=f'The {label}, encrypted in the database.')
