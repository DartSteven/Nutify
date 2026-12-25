"""Encrypt stored secrets with a key derived from SECRET_KEY for one purpose."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os

from cryptography.fernet import Fernet
from flask import current_app, has_app_context


def _fernet(purpose: str) -> Fernet:
    secret = current_app.config.get('SECRET_KEY') if has_app_context() else os.getenv('SECRET_KEY')
    if not secret:
        raise RuntimeError('SECRET_KEY is required to store secrets')
    key = secret if isinstance(secret, bytes) else str(secret).encode('utf-8')
    derived = hmac.new(key, f'nutify:{purpose}:v1'.encode('utf-8'), hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_text(purpose: str, value: str) -> str:
    return _fernet(purpose).encrypt(value.encode('utf-8')).decode('ascii')


def decrypt_text(purpose: str, value: str) -> str:
    return _fernet(purpose).decrypt(value.encode('ascii')).decode('utf-8')
