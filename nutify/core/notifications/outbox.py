"""Durable, ordered retries for UPS event notifications."""

import hashlib
import json
import logging
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from threading import Thread

logger = logging.getLogger(__name__)
BACKOFF = (15, 30, 60, 120, 300)
LEASE = 240
MAX_AGE = 24 * 60 * 60


def http_failure(response):
    status = getattr(response, "status_code", None) or response.code
    retryable = status in (408, 429) or 500 <= status < 600
    value = (response.headers or {}).get('Retry-After', '').strip()
    try:
        if value and not value.isdecimal():
            delay = parsedate_to_datetime(value).timestamp() - time.time()
        else:
            delay = int(value or 0)
    except (TypeError, ValueError, OverflowError):
        delay = 0
    return {'retryable': retryable, 'retry_after': min(MAX_AGE, max(0, int(delay)))}


def route(*parts):
    """Compare destinations without persisting private URLs or chat IDs."""
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def _path():
    from core.settings import INSTANCE_PATH

    return Path(INSTANCE_PATH) / 'notification-outbox.sqlite'


@contextmanager
def _connect():
    path = _path()
    if not path.exists():
        path.touch(mode=0o600)
    with closing(sqlite3.connect(path, timeout=2)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("PRAGMA user_version").fetchone()[0]:
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS pending (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, channel TEXT NOT NULL,
                    destination TEXT NOT NULL, target INTEGER, event TEXT NOT NULL,
                    payload TEXT NOT NULL, created INTEGER NOT NULL,
                    due INTEGER NOT NULL, attempt INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS route ON pending(channel, destination, id);
                PRAGMA user_version=1;
                COMMIT;
            """)
        with db:
            yield db


def _enqueue(channel, destination, target, event, payload):
    now = int(time.time())
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        queued = db.execute(
            "SELECT 1 FROM pending WHERE channel=? AND destination=? LIMIT 1",
            (channel, destination),
        ).fetchone()
        # If the sender exits mid-request, the worker takes over after the lease expires.
        cursor = db.execute("""
            INSERT INTO pending(channel, destination, target, event, payload, created, due, attempt)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (channel, destination, target, event, json.dumps(payload), now,
              now if queued else now + LEASE, 0 if queued else 1))
        return None if queued else cursor.lastrowid


def _claim():
    if not _path().exists():
        return None
    now = int(time.time())
    with _connect() as db:
        if not db.execute("SELECT 1 FROM pending LIMIT 1").fetchone():
            return None
        db.execute("BEGIN IMMEDIATE")
        expired = db.execute("DELETE FROM pending WHERE created <= ?", (now - MAX_AGE,))
        if expired.rowcount:
            logger.warning("Expired %d undelivered notifications", expired.rowcount)
        row = db.execute("""
            SELECT * FROM pending p WHERE due <= ? AND NOT EXISTS (
                SELECT 1 FROM pending older
                WHERE older.channel=p.channel AND older.destination=p.destination
                AND older.id<p.id
            ) ORDER BY due, id LIMIT 1
        """, (now,)).fetchone()
        if row:
            db.execute("UPDATE pending SET due=?, attempt=attempt+1 WHERE id=?",
                       (now + LEASE, row['id']))
        return row


def _finish(row_id, attempt, result):
    # A slow request must not overwrite a newer worker's result.
    with _connect() as db:
        if result.get('retryable'):
            delay = max(BACKOFF[min(attempt, len(BACKOFF)) - 1], result.get('retry_after', 0))
            db.execute("UPDATE pending SET due=? WHERE id=? AND attempt=?",
                       (int(time.time()) + delay, row_id, attempt))
            result['queued'] = True
        else:
            db.execute("DELETE FROM pending WHERE id=? AND attempt=?", (row_id, attempt))


def deliver(channel, destination, target, event, payload, send):
    """Save a text snapshot before sending. Only the live call needs the attachment."""
    try:
        row_id = _enqueue(channel, destination, target, event, payload)
    except (OSError, sqlite3.Error, TypeError, ValueError):
        logger.exception("Cannot queue %s event, attempting direct delivery", channel)
        return send()
    if row_id is None:
        return {'success': False, 'queued': True, 'message': 'Queued behind an earlier event'}

    result = send()
    try:
        _finish(row_id, 1, result)
    except sqlite3.Error:
        logger.exception("Could not record delivery of notification %s", row_id)
    return result


def _drain_one(app, handlers):
    row = _claim()
    if row is None:
        return False

    # The claim has committed, so network I/O holds no queue lock.
    try:
        stamp = datetime.fromtimestamp(row['created'], timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
        with app.app_context():
            result = handlers[row['channel']](row, json.loads(row['payload']), stamp)
    except Exception as exc:
        # A failed lookup does not mean the user disabled the route.
        logger.warning("Cannot replay %s event %s (%s)", row['channel'], row['id'], type(exc).__name__)
        result = {'retryable': True}
    _finish(row['id'], row['attempt'] + 1, result)
    return True


def start_worker(app, handlers):
    def run():
        while True:
            try:
                if _drain_one(app, handlers):
                    continue
            except Exception:
                logger.exception("Notification outbox processing failed")
            time.sleep(5)

    Thread(target=run, name='notification-outbox', daemon=True).start()
