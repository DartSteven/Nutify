"""SQLite helpers that work without the ORM: live backups and account lookup."""

from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone


def backup_sqlite_file(db_path: str, backup_dir: str | None = None, label: str = 'backup') -> str:
    """Copy a live SQLite database with the SQLite backup API and return the new path."""
    target_dir = backup_dir or os.path.join(os.path.dirname(db_path), 'backups')
    os.makedirs(target_dir, mode=0o700, exist_ok=True)

    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
    backup_path = os.path.join(target_dir, f'nutify_{label}_{stamp}.db')

    with closing(sqlite3.connect(db_path, timeout=30)) as source:
        with closing(sqlite3.connect(backup_path)) as destination:
            os.chmod(backup_path, 0o600)
            source.backup(destination)
    return backup_path


def database_has_accounts(db_path: str) -> bool:
    """Return False only when the file certainly holds no user account."""
    try:
        with closing(sqlite3.connect(f'file:{db_path}?mode=ro', uri=True, timeout=10)) as connection:
            return connection.execute('SELECT 1 FROM orm_login LIMIT 1').fetchone() is not None
    except sqlite3.Error as exc:
        return 'no such table' not in str(exc)
