"""Settings applied to every SQLite connection of this process."""

from __future__ import annotations

import sqlite3

from sqlalchemy import event
from sqlalchemy.engine import Engine

# The web application and the upsmon notifier write to the same file: a writer
# waits for the other one instead of failing with "database is locked".
_BUSY_TIMEOUT_MS = 20000


@event.listens_for(Engine, 'connect')
def _configure_connection(connection, _record) -> None:
    if isinstance(connection, sqlite3.Connection):
        connection.execute(f'PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}')
