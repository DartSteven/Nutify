"""Additive schema synchronization between ORM models and SQLite tables.

Tables are never dropped here: a missing column is added in place and every
existing row is kept.
"""

from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateColumn

from core.logger import database_logger as logger


def missing_columns(engine, model) -> list:
    """Return model columns that do not exist yet in the database table."""
    table = model.__table__
    existing = {column['name'] for column in inspect(engine).get_columns(table.name)}
    return [column for column in table.columns if column.name not in existing]


def _constant_default(column):
    """Return the constant Python default of a column, or None."""
    default = column.default
    if default is None or not getattr(default, 'is_scalar', False):
        return None
    return default.arg


def add_missing_columns(engine, model) -> list[str]:
    """Add every missing column of one table and fill constant defaults."""
    table = model.__table__
    pending = missing_columns(engine, model)
    if not pending:
        return []

    preparer = engine.dialect.identifier_preparer
    table_name = preparer.quote(table.name)
    added = []
    with engine.begin() as connection:
        for column in pending:
            # SQLite accepts a new NOT NULL or UNIQUE column only on empty tables,
            # so the column is added as nullable and existing rows are then filled.
            column_name = preparer.quote(column.name)
            column_type = column.type.compile(dialect=engine.dialect)
            connection.execute(text(f'ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}'))

            default = _constant_default(column)
            if default is not None:
                connection.execute(table.update().values({column.name: default}))
            elif column.server_default is not None:
                definition = str(CreateColumn(column).compile(dialect=engine.dialect))
                expression = definition.split(' DEFAULT ', 1)[1].removesuffix(' NOT NULL')
                connection.execute(text(f'UPDATE {table_name} SET {column_name} = {expression}'))
            added.append(column.name)

        for index in table.indexes:
            if any(column.name in added for column in index.columns):
                index.create(connection, checkfirst=True)

    logger.info('✅ Added missing columns to %s: %s', table.name, ', '.join(added))
    return added
