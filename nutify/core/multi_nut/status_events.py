"""Begin and end events for UPS states reported in ups.status."""

from __future__ import annotations

from threading import Lock
from typing import Dict, FrozenSet, List

from core.notifications.event_types import STATUS_EVENTS

from .power_events import parse_status_tokens


_lock = Lock()
_active_states: Dict[int, FrozenSet[str]] = {}


def forget_status_events(target_id: int) -> None:
    """Drop the state of a deleted target, whose id can be assigned again."""
    with _lock:
        _active_states.pop(int(target_id), None)


def collect_status_events(target_id: int, metrics: Dict[str, object]) -> List[str]:
    """Compare the reported states with the previous poll of the same target.

    The first sample only records the current states, so a restart does not
    announce conditions that were already active.
    """
    tokens = parse_status_tokens((metrics or {}).get('ups_status'))
    if not tokens or 'WAIT' in tokens:
        return []

    current = frozenset(code for code in STATUS_EVENTS if code in tokens)
    with _lock:
        previous = _active_states.get(int(target_id))
        _active_states[int(target_id)] = current
    if previous is None:
        return []

    started = [code for code in STATUS_EVENTS if code in current - previous]
    ended = [f'NOT{code}' for code in STATUS_EVENTS if code in previous - current]
    return started + ended
