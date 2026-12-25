"""Message encryption (RFC 8291) and server identification (RFC 8292)."""

from __future__ import annotations

import base64
import json
import os
import time
from typing import Optional

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


_CURVE = ec.SECP256R1()
_RECORD_SIZE = 4096
_TOKEN_LIFETIME_SECONDS = 12 * 3600


def b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b'=').decode('ascii')


def b64decode(value: str) -> bytes:
    text = str(value or '').strip()
    return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))


def _public_bytes(key) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _private_key(value: str):
    return ec.derive_private_key(int.from_bytes(b64decode(value), 'big'), _CURVE)


def generate_private_key() -> str:
    number = ec.generate_private_key(_CURVE).private_numbers().private_value
    return b64encode(number.to_bytes(32, 'big'))


def public_key_for(private_key: str) -> str:
    return b64encode(_public_bytes(_private_key(private_key)))


def _hkdf(secret: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(secret)


def encrypt_payload(
    payload: bytes,
    p256dh: str,
    auth: str,
    *,
    sender_private_key: Optional[str] = None,
    salt: Optional[bytes] = None,
) -> bytes:
    """Return one aes128gcm record readable only by the subscribed browser.

    The sender key and the salt are random; tests fix them to check the
    published RFC 8291 example.
    """
    sender = _private_key(sender_private_key) if sender_private_key else ec.generate_private_key(_CURVE)
    salt = salt or os.urandom(16)
    receiver_public = b64decode(p256dh)
    sender_public = _public_bytes(sender)
    shared = sender.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(_CURVE, receiver_public))

    key_info = b'WebPush: info\x00' + receiver_public + sender_public
    secret = _hkdf(shared, b64decode(auth), key_info, 32)
    content_key = _hkdf(secret, salt, b'Content-Encoding: aes128gcm\x00', 16)
    nonce = _hkdf(secret, salt, b'Content-Encoding: nonce\x00', 12)

    header = salt + _RECORD_SIZE.to_bytes(4, 'big') + bytes([len(sender_public)]) + sender_public
    return header + AESGCM(content_key).encrypt(nonce, payload + b'\x02', None)


def authorization_header(private_key: str, audience: str, subject: str) -> str:
    """Build the VAPID header that identifies this server to the push service."""
    claims = {'aud': audience, 'exp': int(time.time()) + _TOKEN_LIFETIME_SECONDS, 'sub': subject}
    parts = [
        b64encode(json.dumps(part, separators=(',', ':')).encode('utf-8'))
        for part in ({'typ': 'JWT', 'alg': 'ES256'}, claims)
    ]
    signing_input = '.'.join(parts).encode('ascii')
    der = _private_key(private_key).sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = utils.decode_dss_signature(der)
    signature = b64encode(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))
    return f"vapid t={signing_input.decode('ascii')}.{signature}, k={public_key_for(private_key)}"
