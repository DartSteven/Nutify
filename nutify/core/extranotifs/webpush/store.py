"""Server key, enabled events and device subscriptions for Web Push."""

from __future__ import annotations

from datetime import datetime
import hashlib
import json
import os
from typing import Dict, Iterable, List, Optional
from urllib.parse import urlsplit

import pytz

from core.logger import system_logger as logger
from core.notifications.event_types import NOTIFICATION_EVENT_TYPES, setting_event_type
from core.settings.feature_store import get_feature, set_feature
from core.settings.secret_box import decrypt_text, encrypt_text

from .crypto import b64decode, generate_private_key, public_key_for


_KEY_FEATURE = 'webpush_key'
_EVENTS_FEATURE = 'webpush_events'
_KEY_PURPOSE = 'webpush-key'
_SUBSCRIPTION_PURPOSE = 'webpush-subscription'
_MAX_DEVICES_PER_USER = 20

# The server posts to the address supplied by the browser, so only known push
# services are accepted. NUTIFY_WEBPUSH_HOSTS adds others, separated by commas.
_PUSH_HOSTS = (
    'fcm.googleapis.com',
    'push.services.mozilla.com',
    'push.apple.com',
    'notify.windows.com',
)


def _models():
    from core.db.ups import db

    return db, db.ModelClasses.WebPushSubscription, db.ModelClasses.LoginAuth


def server_private_key() -> str:
    """Return the instance key, creating it on first use."""
    stored = get_feature(_KEY_FEATURE, strict=True)
    if stored:
        try:
            return decrypt_text(_KEY_PURPOSE, stored)
        except Exception:
            # Devices are bound to the lost key and have to register again.
            logger.warning('Web Push key cannot be decrypted with the current SECRET_KEY; creating a new one')
            db, model, _login = _models()
            db.session.query(model).delete(synchronize_session=False)
            db.session.commit()
    key = generate_private_key()
    set_feature(_KEY_FEATURE, encrypt_text(_KEY_PURPOSE, key))
    return key


def server_public_key() -> str:
    return public_key_for(server_private_key())


def get_enabled_events(target_id: int) -> List[str]:
    stored = get_feature(_EVENTS_FEATURE, target_id, [])
    return [code for code in NOTIFICATION_EVENT_TYPES if isinstance(stored, list) and code in stored]


def set_enabled_events(target_id: int, events: Iterable[str]) -> List[str]:
    if not isinstance(events, list) or any(code not in NOTIFICATION_EVENT_TYPES for code in events):
        raise ValueError('Unknown event type')
    selected = [code for code in NOTIFICATION_EVENT_TYPES if code in events]
    set_feature(_EVENTS_FEATURE, selected, target_id)
    return selected


def is_event_enabled(event_type: str, target_id: int) -> bool:
    return setting_event_type(event_type) in get_enabled_events(target_id)


def _allowed_hosts() -> tuple:
    extra = os.getenv('NUTIFY_WEBPUSH_HOSTS', '')
    return _PUSH_HOSTS + tuple(host.strip().lower() for host in extra.split(',') if host.strip())


def _validated_endpoint(value) -> str:
    endpoint = str(value or '').strip()
    parts = urlsplit(endpoint)
    host = (parts.hostname or '').lower()
    allowed = any(host == item or host.endswith(f'.{item}') for item in _allowed_hosts())
    if parts.scheme != 'https' or parts.username or parts.port not in (None, 443) or not allowed:
        raise ValueError('This browser uses a push service that is not allowed')
    if len(endpoint) > 1000:
        raise ValueError('Invalid push subscription')
    return endpoint


def _endpoint_hash(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode('utf-8')).hexdigest()


def save_subscription(user_id: int, subscription: dict, label: str):
    """Register the calling browser, or refresh its existing registration."""
    if not isinstance(subscription, dict) or not isinstance(subscription.get('keys'), dict):
        raise ValueError('Invalid push subscription')
    endpoint = _validated_endpoint(subscription.get('endpoint'))
    p256dh = str(subscription['keys'].get('p256dh') or '')
    auth = str(subscription['keys'].get('auth') or '')
    try:
        valid_keys = len(b64decode(p256dh)) == 65 and len(b64decode(auth)) == 16
    except ValueError:
        valid_keys = False
    if not valid_keys:
        raise ValueError('Invalid push subscription keys')

    db, model, _login = _models()
    endpoint_hash = _endpoint_hash(endpoint)
    row = db.session.query(model).filter_by(endpoint_hash=endpoint_hash).first()
    if row is None:
        if db.session.query(model).filter_by(user_id=int(user_id)).count() >= _MAX_DEVICES_PER_USER:
            raise ValueError('Too many registered devices; remove one first')
        row = model(endpoint_hash=endpoint_hash)
        db.session.add(row)
    row.user_id = int(user_id)
    row.label = (str(label or '').strip() or 'Browser')[:80]
    row.p256dh = p256dh
    row.credentials = encrypt_text(_SUBSCRIPTION_PURPOSE, json.dumps({'endpoint': endpoint, 'auth': auth}))
    row.last_error = None
    db.session.commit()
    return row


def _isoformat(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=pytz.UTC)).isoformat()


def list_devices(user_id: Optional[int] = None) -> List[Dict[str, object]]:
    """Return the devices of one user, or of everybody when no user is given."""
    db, model, login = _models()
    query = db.session.query(model, login.username).outerjoin(login, login.id == model.user_id)
    if user_id is not None:
        query = query.filter(model.user_id == int(user_id))
    return [
        {
            'id': row.id,
            'label': row.label,
            'username': username or '',
            'fingerprint': row.endpoint_hash,
            'created_at': _isoformat(row.created_at),
            'last_success_at': _isoformat(row.last_success_at),
            'last_error': row.last_error,
        }
        for row, username in query.order_by(model.id.asc()).all()
    ]


def delete_device(device_id: int, user_id: Optional[int] = None) -> bool:
    db, model, _login = _models()
    query = db.session.query(model).filter_by(id=int(device_id))
    if user_id is not None:
        query = query.filter_by(user_id=int(user_id))
    deleted = query.delete(synchronize_session=False)
    db.session.commit()
    return bool(deleted)


def stage_user_devices_deletion(user_id: int) -> None:
    """Remove a user's devices inside the caller's transaction."""
    db, model, _login = _models()
    db.session.query(model).filter_by(user_id=int(user_id)).delete(synchronize_session=False)


def load_recipients(device_id: Optional[int] = None) -> List[Dict[str, object]]:
    """Return delivery data for the devices of active users."""
    from core.auth import is_auth_disabled

    db, model, login = _models()
    query = db.session.query(model)
    if not is_auth_disabled():
        query = query.join(login, login.id == model.user_id).filter(login.is_active.is_(True))
    if device_id is not None:
        query = query.filter(model.id == int(device_id))
    recipients = []
    for row in query.all():
        try:
            credentials = json.loads(decrypt_text(_SUBSCRIPTION_PURPOSE, row.credentials))
        except Exception:
            logger.warning('Web Push device id=%s cannot be decrypted and is skipped', row.id)
            continue
        recipients.append({'id': row.id, 'p256dh': row.p256dh, **credentials})
    return recipients


def record_delivery(device_id: int, *, error: Optional[str] = None, expired: bool = False) -> None:
    db, model, _login = _models()
    row = db.session.query(model).filter_by(id=int(device_id)).first()
    if row is None:
        return
    if expired:
        db.session.delete(row)
    elif error:
        row.last_error = error[:200]
    else:
        row.last_success_at = datetime.now(pytz.UTC)
        row.last_error = None
    db.session.commit()
