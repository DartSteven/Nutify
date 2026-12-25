"""Optional delay that hides outages shorter than the configured time.

A delayed notification is sent only when the condition lasted at least the
configured number of seconds. The recorded events decide, so the poller and
the ``upsmon`` notifier reach the same answer although they are separate
processes. Critical events are never delayed.
"""

from __future__ import annotations

from datetime import timedelta
import time
from typing import Optional

from core.settings.feature_store import get_feature, set_feature

from .event_types import STATUS_END_EVENTS


FEATURE_NAME = 'notification_delay'
MAX_DELAY_SECONDS = 300
_COMMIT_MARGIN_SECONDS = 1

# End event -> events that open the episode it closes.
_EPISODES = {
    'ONLINE': ('ONBATT',),
    'COMMOK': ('COMMBAD', 'NOCOMM'),
    **{end: (start,) for end, start in STATUS_END_EVENTS.items()},
}
_END_BY_START = {start: end for end, starts in _EPISODES.items() for start in starts}

# After one of these the recovery is always announced.
_CRITICAL_EVENTS = ('LOWBATT', 'SHUTDOWN', 'FSD')


def get_notification_delay(target_id: Optional[int]) -> int:
    if target_id is None:
        return 0
    stored = get_feature(FEATURE_NAME, target_id, 0)
    return stored if isinstance(stored, int) and 0 < stored <= MAX_DELAY_SECONDS else 0


def set_notification_delay(target_id: int, seconds) -> int:
    if isinstance(seconds, bool) or not isinstance(seconds, int) or not 0 <= seconds <= MAX_DELAY_SECONDS:
        raise ValueError(f'The delay must be a whole number of seconds from 0 to {MAX_DELAY_SECONDS}')
    set_feature(FEATURE_NAME, seconds, target_id)
    return seconds


def opens_episode(event_type: str) -> bool:
    """Return True for events whose notification has to wait."""
    return event_type in _END_BY_START


def is_short_episode(session, event_model, event_type: str, scope_target_id: Optional[int], delay: int) -> bool:
    """Return True when the latest episode of this event ended within the delay."""
    end_type = event_type if event_type in _EPISODES else _END_BY_START.get(event_type)
    if end_type is None:
        return False

    def rows(*event_types):
        query = session.query(event_model).filter(event_model.event_type.in_(event_types))
        if scope_target_id is None:
            return query.filter(event_model.target_id.is_(None))
        return query.filter(event_model.target_id == int(scope_target_id))

    event = rows(event_type).order_by(event_model.id.desc()).first()
    if event is None:
        return False
    end = event if event_type == end_type else (
        rows(end_type).filter(event_model.id > event.id).order_by(event_model.id.asc()).first()
    )
    if end is None:
        return False

    previous_end = rows(end_type).filter(event_model.id < end.id).order_by(event_model.id.desc()).first()
    after_id = previous_end.id if previous_end is not None else 0
    start = (
        rows(*_EPISODES[end_type])
        .filter(event_model.id > after_id, event_model.id < end.id)
        .order_by(event_model.id.asc())
        .first()
    )
    if start is None or end.timestamp_utc - start.timestamp_utc >= timedelta(seconds=delay):
        return False
    if end_type != 'ONLINE':
        return True
    critical = rows(*_CRITICAL_EVENTS).filter(event_model.id > start.id, event_model.id < end.id)
    return critical.first() is None


def wait_until_confirmed(session, event_model, event_type: str, scope_target_id: Optional[int], delay: int) -> bool:
    """Wait when needed and return True when the notification has to be sent."""
    if opens_episode(event_type):
        time.sleep(delay + _COMMIT_MARGIN_SECONDS)
        session.rollback()
    return not is_short_episode(session, event_model, event_type, scope_target_id, delay)
