"""Database integrity checks.

The checks repair the schema only by adding what is missing. They never drop a
table or a row: unreadable secrets and unexpected column types are reported.
"""

from __future__ import annotations

from sqlalchemy import inspect

from core.db.schema_sync import add_missing_columns, missing_columns
from core.db.sqlite_backup import backup_sqlite_file
from core.logger import database_logger as logger

# Legacy telemetry tables are handled by the database initializer.
_LEGACY_TABLES = frozenset({'ups_static_data', 'ups_dynamic_data'})

_ENCRYPTED_FIELDS = {
    'ups_opt_mail_config': ('password',),
    'ups_opt_ntfy': ('topic', 'username', 'password'),
    'ups_opt_telegram': ('bot_token', 'chat_id'),
    'ups_opt_webhook': ('url', 'auth_username', 'auth_password', 'auth_token'),
}


def find_unreadable_secrets(model) -> list[tuple[int, str]]:
    """Return (row id, field) pairs that the current SECRET_KEY cannot decrypt."""
    unreadable = []
    for row in model.query.all():
        for field in _ENCRYPTED_FIELDS.get(model.__tablename__, ()):
            if getattr(row, f'_{field}', None) and getattr(row, field) is None:
                unreadable.append((row.id, field))
    return unreadable


def _collect_models(db) -> dict:
    container = getattr(db, 'ModelClasses', None)
    if container is None:
        return {}
    return {
        model.__tablename__: model
        for model in vars(container).values()
        if hasattr(model, '__tablename__')
    }


def _backup_before_change(db, tables: list[str]) -> None:
    """Keep a copy of the database before its schema changes."""
    db_path = db.engine.url.database
    if not db_path or db_path == ':memory:':
        return
    backup_path = backup_sqlite_file(db_path, label='before_upgrade')
    logger.info('💾 Database copied to %s before updating: %s', backup_path, ', '.join(tables))


def _check_secrets(model) -> str:
    unreadable = find_unreadable_secrets(model)
    if not unreadable:
        return 'OK'
    logger.error(
        '❌ %s: the current SECRET_KEY cannot read %s. The rows were kept: restore the '
        'previous SECRET_KEY or enter these values again.',
        model.__tablename__,
        ', '.join(f'{field} (id {row_id})' for row_id, field in unreadable),
    )
    return 'UNREADABLE_SECRETS'


def check_database_integrity(db) -> dict[str, str]:
    """Create missing tables and columns, then report unreadable secrets.

    Raises when the schema cannot be updated, so the application never runs
    against a partially updated database.
    """
    models = _collect_models(db)
    if not models:
        logger.warning('⚠️ db.ModelClasses not available, skipping schema verification')
        return {}

    existing_tables = set(inspect(db.engine).get_table_names())
    checked = {name: model for name, model in models.items() if name not in _LEGACY_TABLES}
    outdated = [
        name for name, model in checked.items()
        if name in existing_tables and missing_columns(db.engine, model)
    ]
    if outdated:
        db.session.remove()
        _backup_before_change(db, outdated)

    results = {}
    for name, model in checked.items():
        if name not in existing_tables:
            model.__table__.create(db.engine, checkfirst=True)
            results[name] = 'CREATED'
            continue
        added = add_missing_columns(db.engine, model) if name in outdated else []
        secrets_state = _check_secrets(model) if name in _ENCRYPTED_FIELDS else 'OK'
        results[name] = 'UPDATED' if added and secrets_state == 'OK' else secrets_state

    logger.info('📊 Integrity check complete: %d tables checked', len(results))
    return results
