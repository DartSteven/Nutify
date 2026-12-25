"""Read and write optional feature settings for the instance or one target."""

from __future__ import annotations

import json
from typing import Any, Optional

from core.logger import system_logger as logger


INSTANCE_SCOPE = 'instance'


def _scope(target_id: Optional[int]) -> str:
    return INSTANCE_SCOPE if target_id is None else f'target:{int(target_id)}'


def _database():
    from core.db.ups import db

    model = getattr(getattr(db, 'ModelClasses', None), 'FeatureSetting', None)
    return db, model


def get_feature(name: str, target_id: Optional[int] = None, default: Any = None, *, strict: bool = False) -> Any:
    """Return the stored document, or the default when nothing usable is stored.

    With ``strict`` a failed read raises. Use it before replacing a document,
    so that a database error is not mistaken for a missing value.
    """
    db, model = _database()
    if model is None:
        return default
    try:
        row = db.session.query(model).filter_by(scope=_scope(target_id), name=name).first()
        return default if row is None else json.loads(row.value)
    except Exception as exc:
        db.session.rollback()
        if strict:
            raise
        logger.warning("Could not read feature setting %s: %s", name, exc)
        return default


def set_feature(name: str, value: Any, target_id: Optional[int] = None) -> None:
    """Create or replace one document."""
    db, model = _database()
    if model is None:
        raise RuntimeError('Feature settings storage is not available')
    scope = _scope(target_id)
    try:
        row = db.session.query(model).filter_by(scope=scope, name=name).first()
        if row is None:
            row = model(scope=scope, name=name)
            db.session.add(row)
        row.value = json.dumps(value)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise


def stage_target_deletion(target_id: int) -> None:
    """Remove the documents of a target inside the caller's transaction."""
    db, model = _database()
    if model is not None:
        db.session.query(model).filter_by(scope=_scope(target_id)).delete(synchronize_session=False)
