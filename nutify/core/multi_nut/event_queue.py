"""Deliver target events in the background, in order, with one queue per target."""

from __future__ import annotations

from queue import Queue
from threading import Lock, Thread
from typing import Callable, Dict

from core.db.ups import db
from core.logger import system_logger as logger

_queues: Dict[int, Queue] = {}
_lock = Lock()


def submit(app, target_id: int, task: Callable[[], None]) -> None:
    """Run a task after the earlier ones of the same target, without blocking the caller."""
    with _lock:
        queue = _queues.get(target_id)
        if queue is None:
            queue = _queues[target_id] = Queue()
            Thread(target=_work, args=(app, queue), name=f'nutify-events-{target_id}', daemon=True).start()
    queue.put(task)


def _work(app, queue: Queue) -> None:
    while True:
        task = queue.get()
        try:
            with app.app_context():
                try:
                    task()
                finally:
                    db.session.remove()
        except Exception as exc:
            logger.error("Target event delivery failed: %s", exc, exc_info=True)
        finally:
            queue.task_done()
