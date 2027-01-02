"""Decide when the result of a poll is worth a database write."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Hashable, Optional, Tuple

_WRITE_INTERVAL = timedelta(seconds=60)


class PollWrites:
    """Remember the last poll of each target and what the database knows of it.

    Targets are read as often as every second, and a commit for each answer
    wears out SD cards. A result is stored when it changes and once per minute.
    """

    def __init__(self):
        self._polled_at: Dict[int, datetime] = {}
        self._stored: Dict[int, Tuple[Hashable, datetime]] = {}

    def mark_polled(self, target_id: int, timestamp: datetime) -> None:
        self._polled_at[target_id] = timestamp

    def last_polled_at(self, target_id: int) -> Optional[datetime]:
        return self._polled_at.get(target_id)

    def is_due(self, target_id: int, result: Hashable, timestamp: datetime) -> bool:
        stored = self._stored.get(target_id)
        return stored is None or stored[0] != result or timestamp - stored[1] >= _WRITE_INTERVAL

    def mark_stored(self, target_id: int, result: Hashable, timestamp: datetime) -> None:
        self._stored[target_id] = (result, timestamp)
