"""Remove every stored row that belongs to one target."""

from __future__ import annotations

from typing import List

from core.db.ups import db
from core.logger import system_logger as logger
from core.settings.feature_store import get_feature, set_feature, stage_target_deletion

_HIGHEST_ID = 'highest_target_id'


def _target_tables() -> List:
    """Tables with a ``target_id`` column, dependent tables first."""
    return [table for table in reversed(db.metadata.sorted_tables) if 'target_id' in table.columns]


def stage_row_deletion(target_id: int) -> None:
    """Delete the rows of a target inside the caller's transaction."""
    existing = set(db.inspect(db.engine).get_table_names())
    stage_target_deletion(target_id)
    for table in _target_tables():
        if table.name in existing:
            db.session.execute(table.delete().where(table.c.target_id == int(target_id)))


def remember_highest_id(target_id: int) -> None:
    """Keep the id from being given to another target after the deletion."""
    if int(target_id) > int(get_feature(_HIGHEST_ID, default=0) or 0):
        set_feature(_HIGHEST_ID, int(target_id))


def next_target_id(highest_stored: int) -> int:
    return max(int(highest_stored or 0), int(get_feature(_HIGHEST_ID, default=0) or 0)) + 1


def drop_queued_notifications(target_id: int) -> None:
    from core.notifications.outbox import discard_target

    try:
        discard_target(target_id)
    except Exception as exc:
        logger.warning('Could not discard queued notifications of target %s: %s', target_id, exc)
