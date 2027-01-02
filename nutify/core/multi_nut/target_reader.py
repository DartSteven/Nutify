"""Read many NUT targets at the same time, without letting a slow one delay the others."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor, wait
from datetime import datetime
from typing import Dict, List, NamedTuple, Tuple

from .connection import run_upsc_command

MAX_PARALLEL_READS = 16
# A cycle waits this long for answers. Later ones are collected by a following cycle.
CYCLE_WAIT_SECONDS = 1.0


class Reading(NamedTuple):
    """The answer of one target."""

    success: bool
    payload: Dict[str, str]
    error: str
    requested_at: datetime


class TargetReader:
    """Run one upsc request per target in the background."""

    def __init__(self, cycle_wait_seconds: float = CYCLE_WAIT_SECONDS):
        self._pool = ThreadPoolExecutor(max_workers=MAX_PARALLEL_READS, thread_name_prefix='nutify-read')
        self._cycle_wait_seconds = cycle_wait_seconds
        self._pending: Dict[int, Tuple[Future, datetime]] = {}

    def is_pending(self, target_id: int) -> bool:
        """Return whether a request of the target is still waiting for its answer."""
        return target_id in self._pending

    def request(self, app, target, timeout: int, requested_at: datetime) -> None:
        """Ask one target for its data; a target has one request at a time."""
        if self.is_pending(target.id):
            return
        arguments = {
            'ups_name': target.ups_name,
            'host': target.host,
            'port': target.port,
            'timeout': timeout,
            'target_id': target.id,
        }

        def read():
            with app.app_context():
                return run_upsc_command(**arguments)

        self._pending[target.id] = (self._pool.submit(read), requested_at)

    def collect(self) -> List[Tuple[int, Reading]]:
        """Return the answers that arrived, waiting a short time for the missing ones."""
        if not self._pending:
            return []
        wait([future for future, _requested_at in self._pending.values()], timeout=self._cycle_wait_seconds)
        answers = []
        for target_id, (future, requested_at) in list(self._pending.items()):
            if not future.done():
                continue
            del self._pending[target_id]
            failure = future.exception()
            if failure is not None:
                answers.append((target_id, Reading(False, {}, str(failure), requested_at)))
            else:
                answers.append((target_id, Reading(*future.result(), requested_at)))
        return answers
