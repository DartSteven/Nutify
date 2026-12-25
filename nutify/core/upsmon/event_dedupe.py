"""Duplicate suppression for UPS events reported by more than one process.

The in-app poller and the ``upsmon`` NOTIFYCMD script both observe the same
transitions. The shared ``ups_events`` table decides which one handles an
event: the first stored row wins and the other process withdraws.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from core.notifications.event_types import STATUS_END_EVENTS


BASE_DEDUPE_WINDOW_SECONDS = 30
_POLLS_TO_CONFIRM_EVENT = 3

# An event is new again once the opposite transition has been recorded.
_RESETTING_EVENTS = {
    'ONLINE': ('ONBATT', 'LOWBATT'),
    'ONBATT': ('ONLINE',),
    'LOWBATT': ('ONLINE',),
    'COMMOK': ('COMMBAD', 'NOCOMM'),
    'COMMBAD': ('COMMOK',),
    'NOCOMM': ('COMMOK',),
    **{end: (start,) for end, start in STATUS_END_EVENTS.items()},
    **{start: (end,) for end, start in STATUS_END_EVENTS.items()},
}


def resolve_dedupe_window(target_id: Optional[int]) -> int:
    """Return how long the poller may lag behind upsmon for this target."""
    if target_id is None:
        return BASE_DEDUPE_WINDOW_SECONDS

    from core.multi_nut.storage import get_target_with_policy

    _target, policy = get_target_with_policy(int(target_id))
    interval = max(0, int(getattr(policy, 'polling_interval', 0) or 0))
    return BASE_DEDUPE_WINDOW_SECONDS + interval * _POLLS_TO_CONFIRM_EVENT


def _scoped_events(session, event_model, target_id: Optional[int]):
    query = session.query(event_model)
    if hasattr(event_model, 'target_id'):
        if target_id is None:
            return query.filter(event_model.target_id.is_(None))
        return query.filter(event_model.target_id == int(target_id))
    return query


def find_recent_duplicate_event(
    *,
    session,
    event_model,
    event_type: str,
    target_id: Optional[int],
    window_seconds: int = BASE_DEDUPE_WINDOW_SECONDS,
    before_id: Optional[int] = None,
):
    """Return the recent row that already reports this transition, if any."""
    normalized_event = str(event_type).upper()
    lower_bound = datetime.now(timezone.utc) - timedelta(seconds=window_seconds)
    query = _scoped_events(session, event_model, target_id).filter(
        event_model.event_type == normalized_event,
        event_model.timestamp_utc >= lower_bound,
    )
    if before_id is not None:
        query = query.filter(event_model.id < before_id)
    existing = query.order_by(event_model.id.desc()).first()
    if existing is None:
        return None

    resetting_events = _RESETTING_EVENTS.get(normalized_event)
    if resetting_events:
        reset_query = _scoped_events(session, event_model, target_id).filter(
            event_model.event_type.in_(resetting_events),
            event_model.id > existing.id,
        )
        if before_id is not None:
            reset_query = reset_query.filter(event_model.id < before_id)
        if reset_query.first() is not None:
            return None
    return existing


def claim_event(session, event, window_seconds: int = BASE_DEDUPE_WINDOW_SECONDS) -> bool:
    """Store the event unless it is already recorded; return True when it is ours."""
    lookup = {
        'session': session,
        'event_model': type(event),
        'event_type': event.event_type,
        'target_id': getattr(event, 'target_id', None),
        'window_seconds': window_seconds,
    }
    if find_recent_duplicate_event(**lookup) is not None:
        return False

    session.add(event)
    session.commit()

    # Another process may have stored the same event between check and commit.
    # SQLite serializes writes, so only the later row finds an earlier one.
    if find_recent_duplicate_event(before_id=event.id, **lookup) is None:
        return True
    session.delete(event)
    session.commit()
    return False
