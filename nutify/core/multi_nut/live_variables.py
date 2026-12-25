"""Variables of the latest poll, kept in memory between the minute snapshots."""

from __future__ import annotations

from threading import Lock
from typing import Dict, Optional, Tuple


_lock = Lock()
_latest: Dict[int, Tuple[Dict[str, object], bool]] = {}


def remember_variables(target_id: int, variables: Dict[str, object]) -> None:
    with _lock:
        _latest[int(target_id)] = (dict(variables or {}), True)


def mark_unreachable(target_id: int) -> None:
    """Keep the last known variables but report that the target does not answer."""
    with _lock:
        variables, _ = _latest.get(int(target_id), ({}, False))
        _latest[int(target_id)] = (variables, False)


def forget_variables(target_id: int) -> None:
    """Drop the variables of a deleted target, whose id can be assigned again."""
    with _lock:
        _latest.pop(int(target_id), None)


def get_live_variables(target_id: int) -> Optional[Tuple[Dict[str, object], bool]]:
    """Return (variables, reachable), or None before the first successful poll."""
    with _lock:
        entry = _latest.get(int(target_id))
    return entry if entry and entry[0] else None
