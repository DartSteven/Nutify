"""Record one event reported by upsmon and notify it once."""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from core.db.ups import db
from core.logger import upsmon_logger as logger
from core.multi_nut.connection import normalize_metrics, run_upsc_command
from core.multi_nut.notifications import dispatch_target_event_notifications
from core.multi_nut.storage import get_latest_target_snapshot, get_target_with_policy
from core.multi_nut.target_scope import resolve_settings_target_id
from core.notifications.delay import get_notification_delay, wait_until_confirmed
from core.upsmon.event_dedupe import claim_event, resolve_dedupe_window
from core.upsmon.event_payload import resolve_target_id_from_payload

from .event_sanity import describe_inconsistent_power_event, is_recent_snapshot
from .time_utils import utc_now

_LIVE_READ_TIMEOUT = 4
_MAX_SNAPSHOT_AGE = 120


def _primary_target_id() -> Optional[int]:
    model = db.ModelClasses.UPSMonitorTarget
    target = model.query.filter_by(enabled=True).order_by(model.is_primary.desc(), model.id.asc()).first()
    return None if target is None else int(target.id)


def resolve_target_id(ups_name: Optional[str]) -> Optional[int]:
    """Return the target of an upsmon UPS name, or the primary one when it has no name."""
    if not ups_name:
        return _primary_target_id()
    target_id = resolve_target_id_from_payload(db, {'ups': ups_name})
    if target_id is None and resolve_settings_target_id(None) is None:
        enabled = db.ModelClasses.UPSMonitorTarget.query.filter_by(enabled=True).count()
        # The only UPS may be known to upsmon by another host name.
        return _primary_target_id() if enabled == 1 else None
    return target_id


def _current_metrics(target) -> Optional[Dict[str, object]]:
    """Read the UPS now, or use a fresh snapshot; None when neither is available."""
    success, raw_payload, error = run_upsc_command(
        ups_name=target.ups_name,
        host=target.host,
        port=target.port,
        timeout=_LIVE_READ_TIMEOUT,
        target_id=int(target.id),
    )
    if success:
        return normalize_metrics(raw_payload, target_id=int(target.id))
    logger.info('Live values of target %s are not available: %s', target.id, error)
    snapshot = get_latest_target_snapshot(int(target.id))
    return snapshot if is_recent_snapshot(snapshot, max_age_seconds=_MAX_SNAPSHOT_AGE) else None


def _close_previous_events(event, target) -> None:
    """Close the open events of the same UPS that precede this one."""
    model = type(event)
    query = model.query.filter(
        model.timestamp_utc_end.is_(None),
        model.id < event.id,
        model.target_id.is_(None) if event.target_id is None else model.target_id == event.target_id,
    )
    if target is None:
        # Without a target only the name tells one UPS from another.
        query = query.filter(model.ups_name == event.ups_name)
    query.update({'timestamp_utc_end': event.timestamp_utc}, synchronize_session=False)
    db.session.commit()


def _record(ups_name: str, event_type: str, target, settings_target_id: Optional[int]) -> bool:
    """Store the event; return False when the poller already handled it.

    A database failure also returns True, because the notification must still
    be sent.
    """
    now = utc_now()
    event = db.ModelClasses.UPSEvent(
        timestamp_utc=now,
        timestamp_utc_begin=now,
        ups_name=ups_name,
        event_type=event_type,
        event_message=f'UPS {ups_name} event: {event_type}',
        source_ip=target.host if target is not None else None,
        acknowledged=False,
        target_id=settings_target_id,
    )
    try:
        if not claim_event(db.session, event, resolve_dedupe_window(target.id if target is not None else None)):
            return False
        _close_previous_events(event, target)
    except Exception:
        db.session.rollback()
        logger.exception('Could not store the %s event of %s', event_type, ups_name)
    return True


def process_event(ups_name: Optional[str], event_type: str) -> Tuple[bool, str]:
    """Handle one upsmon event and return the outcome with a short explanation."""
    target_id = resolve_target_id(ups_name)
    target, policy = get_target_with_policy(target_id) if target_id is not None else (None, None)
    metrics = _current_metrics(target) if target is not None else None
    contradiction = describe_inconsistent_power_event(event_type, metrics)
    if contradiction:
        return True, f'ignored: {contradiction}'

    settings_target_id = resolve_settings_target_id(target_id)
    name = ups_name or (f'{target.ups_name}@{target.host}' if target is not None else 'upsmon')
    if not _record(name, event_type, target, settings_target_id):
        return True, 'already handled'
    if target is None or policy is None:
        return True, 'stored, but it belongs to no monitored UPS'

    # upsmon runs the notifier as a separate process, so waiting here blocks nothing.
    delay = get_notification_delay(target_id)
    if delay and not wait_until_confirmed(
            db.session, db.ModelClasses.UPSEvent, event_type, settings_target_id, delay):
        return True, f'not notified: it lasted less than {delay} seconds'

    result = dispatch_target_event_notifications(target, policy, event_type, metrics)
    outcomes = {
        channel: 'sent' if details.get('success') else details.get('message') or 'failed'
        for channel, details in result['results'].items()
    }
    return bool(result['success']), f"notification scope {result['scope']}: {outcomes}"
