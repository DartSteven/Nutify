"""Deliver encrypted notifications to the registered browsers."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
import time
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlsplit

import requests

from core.logger import system_logger as logger

from . import store
from .crypto import authorization_header, encrypt_payload


_TIMEOUT_SECONDS = 10
_MAX_RETRY_WAIT_SECONDS = 10
_DEFAULT_SUBJECT = 'https://github.com/DartSteven/Nutify'
_URGENT_EVENTS = frozenset({'ONBATT', 'LOWBATT', 'SHUTDOWN', 'FSD', 'OFF', 'OVER', 'ALARM'})
_TTL_SECONDS = 3600
_SHORT_TTL_SECONDS = 300  # A late "battery low" message would be misleading.


def _retry_wait(response) -> Optional[float]:
    if response.status_code not in (429, 503):
        return None
    try:
        wait = float(response.headers.get('Retry-After', 1))
    except ValueError:
        return None
    return wait if 0 <= wait <= _MAX_RETRY_WAIT_SECONDS else None


def _post(recipient: Dict[str, Any], private_key: str, payload: bytes, urgent: bool, ttl: int) -> Dict[str, Any]:
    """Send one message; runs in a worker without database access."""
    endpoint = recipient['endpoint']
    parts = urlsplit(endpoint)
    try:
        headers = {
            'Authorization': authorization_header(
                private_key,
                f'{parts.scheme}://{parts.netloc}',
                os.getenv('NUTIFY_WEBPUSH_SUBJECT', '').strip() or _DEFAULT_SUBJECT,
            ),
            'Content-Encoding': 'aes128gcm',
            'Content-Type': 'application/octet-stream',
            'TTL': str(ttl),
            'Urgency': 'high' if urgent else 'normal',
        }
        body = encrypt_payload(payload, recipient['p256dh'], recipient['auth'])
        for attempt in range(2):
            response = requests.post(
                endpoint, data=body, headers=headers, timeout=_TIMEOUT_SECONDS, allow_redirects=False)
            wait = _retry_wait(response) if attempt == 0 else None
            if wait is None:
                break
            time.sleep(wait)
    except requests.RequestException as exc:
        return {'id': recipient['id'], 'error': f'Push service not reachable ({type(exc).__name__})'}
    except ValueError:
        return {'id': recipient['id'], 'error': 'The stored subscription is not valid'}
    if response.status_code in (404, 410):
        return {'id': recipient['id'], 'error': 'The device is no longer registered', 'expired': True}
    if not 200 <= response.status_code < 300:
        return {'id': recipient['id'], 'error': f'Push service answered HTTP {response.status_code}'}
    return {'id': recipient['id']}


def _deliver(recipients: List[Dict[str, Any]], message: Dict[str, str], *, urgent: bool, ttl: int) -> Dict[str, Any]:
    if not recipients:
        return {'success': False, 'skipped': True, 'message': 'No devices registered'}
    private_key = store.server_private_key()
    payload = json.dumps(message).encode('utf-8')
    with ThreadPoolExecutor(max_workers=min(8, len(recipients))) as pool:
        outcomes: Iterable[Dict[str, Any]] = list(
            pool.map(lambda recipient: _post(recipient, private_key, payload, urgent, ttl), recipients))

    errors = []
    for outcome in outcomes:
        store.record_delivery(outcome['id'], error=outcome.get('error'), expired=outcome.get('expired', False))
        if outcome.get('error'):
            errors.append(outcome['error'])
            logger.warning('Web Push delivery failed for device id=%s: %s', outcome['id'], outcome['error'])
    delivered = len(recipients) - len(errors)
    detail = f' ({errors[0]})' if errors else ''
    return {
        'success': delivered > 0,
        'message': f'Delivered to {delivered} of {len(recipients)} devices{detail}',
    }


def _event_message(card: Dict[str, Any]) -> Dict[str, str]:
    """Keep the text short and free of addresses and serial numbers."""
    context = card.get('context') or {}
    metrics = card.get('metrics') or {}
    name = context.get('targetName') or context.get('serverName') or 'UPS'
    details = [str(card.get('message') or '')]
    if metrics.get('batteryPercent') is not None:
        details.append(f"Battery {round(metrics['batteryPercent'])}%")
    if metrics.get('runtimeSeconds'):
        details.append(f"{round(metrics['runtimeSeconds'] / 60)} min left")
    return {
        'title': f"{name}: {card.get('title') or 'UPS event'}",
        'body': ' · '.join(part for part in details if part),
        'tag': f"nutify-{context.get('targetId') or 'ups'}",
    }


def send_event_notification(event_type: str, target_id: int, notification_card: Dict[str, Any]) -> Dict[str, Any]:
    """Notify every device when the event is enabled for this target."""
    if not store.is_event_enabled(event_type, target_id):
        return {'success': False, 'skipped': True, 'message': f'Web Push is disabled for {event_type}'}
    return _deliver(
        store.load_recipients(),
        _event_message(notification_card),
        urgent=event_type in _URGENT_EVENTS,
        ttl=_SHORT_TTL_SECONDS if event_type == 'LOWBATT' else _TTL_SECONDS,
    )


def send_test_notification(device_id: int) -> Dict[str, Any]:
    message = {'title': 'Nutify', 'body': 'Notifications work on this device.', 'tag': 'nutify-test'}
    return _deliver(store.load_recipients(device_id), message, urgent=True, ttl=_SHORT_TTL_SECONDS)
