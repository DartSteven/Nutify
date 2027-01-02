"""Durable retries for UPS event notifications.

Every event has its own outcome, so one that a destination keeps refusing never
holds back the others. Pending events of a destination are retried together,
oldest first, to keep their order when the network returns.
"""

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

from .event_types import CRITICAL_EVENTS

logger = logging.getLogger(__name__)
BACKOFF = (15, 30, 60, 120, 300)
LEASE = 240
MAX_AGE = 24 * 60 * 60
POLL_SECONDS = 5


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
            # "leased" marks a request in progress until "due"; "hold" is the
            # earliest time the destination accepts a retry; "passed" marks an
            # event that failed while the same destination accepted another one.
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS pending (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, channel TEXT NOT NULL,
                    destination TEXT NOT NULL, target INTEGER, event TEXT NOT NULL,
                    payload TEXT NOT NULL, created INTEGER NOT NULL,
                    due INTEGER NOT NULL, hold INTEGER NOT NULL DEFAULT 0,
                    leased INTEGER NOT NULL DEFAULT 0, passed INTEGER NOT NULL DEFAULT 0,
                    attempt INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS route ON pending(channel, destination, id);
                PRAGMA user_version=1;
                COMMIT;
            """)
        with db:
            yield db


def discard_target(target):
    """Drop the events still waiting for a deleted target."""
    if _path().exists():
        with _connect() as db:
            db.execute("DELETE FROM pending WHERE target=?", (int(target),))


def _wake(db, channel, destination, now):
    """Retry the waiting events of a destination without waiting for their backoff."""
    db.execute("""
        UPDATE pending SET due=? WHERE channel=? AND destination=? AND leased=0 AND hold<=?
    """, (now, channel, destination, now))


def _enqueue(channel, destination, target, event, payload):
    """Store an event and return its id, or None when the worker has to send it."""
    now = int(time.time())
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        behind = event not in CRITICAL_EVENTS and db.execute(
            "SELECT 1 FROM pending WHERE channel=? AND destination=? AND passed=0 LIMIT 1",
            (channel, destination),
        ).fetchone()
        if behind:
            _wake(db, channel, destination, now)
        # If the sender exits mid-request, the worker takes over after the lease expires.
        cursor = db.execute("""
            INSERT INTO pending(channel, destination, target, event, payload, created, due, leased, attempt)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (channel, destination, target, event, json.dumps(payload), now,
              now if behind else now + LEASE, 0 if behind else 1, 0 if behind else 1))
        return None if behind else cursor.lastrowid


def _due_events(channel):
    """Return the ids to retry now for the destination that has waited longest."""
    if not _path().exists():
        return []
    now = int(time.time())
    with _connect() as db:
        if not db.execute("SELECT 1 FROM pending WHERE channel=? LIMIT 1", (channel,)).fetchone():
            return []
        expired = db.execute("DELETE FROM pending WHERE channel=? AND created<=?", (channel, now - MAX_AGE))
        if expired.rowcount:
            logger.warning("Expired %d undelivered %s notifications", expired.rowcount, channel)
        first = db.execute(
            "SELECT destination FROM pending WHERE channel=? AND due<=? ORDER BY due, id LIMIT 1",
            (channel, now),
        ).fetchone()
        if first is None:
            return []
        return [row['id'] for row in db.execute("""
            SELECT id FROM pending WHERE channel=? AND destination=? AND hold<=?
            AND (leased=0 OR due<=?) ORDER BY id
        """, (channel, first['destination'], now, now))]


def _claim(row_id):
    now = int(time.time())
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        claimed = db.execute("""
            UPDATE pending SET leased=1, due=?, attempt=attempt+1
            WHERE id=? AND (leased=0 OR due<=?)
        """, (now + LEASE, row_id, now))
        if not claimed.rowcount:
            return None
        return db.execute("SELECT * FROM pending WHERE id=?", (row_id,)).fetchone()


def _forget_dns_answers():
    """Look the host up again next time: eventlet keeps "no such host" for minutes."""
    try:
        from eventlet.support import greendns

        greendns.resolver.clear()
    except Exception as exc:
        logger.debug("Cannot reset the DNS cache: %s", exc)


def _finish(row_id, attempt, result):
    if result.get('retryable'):
        _forget_dns_answers()
    # A slow request must not overwrite a newer worker's result.
    now = int(time.time())
    with _connect() as db:
        if result.get('retryable'):
            retry_after = result.get('retry_after', 0)
            delay = max(BACKOFF[min(attempt, len(BACKOFF)) - 1], retry_after)
            db.execute("UPDATE pending SET leased=0, due=?, hold=? WHERE id=? AND attempt=?",
                       (now + delay, now + retry_after, row_id, attempt))
            result['queued'] = True
            return
        row = db.execute("SELECT channel, destination FROM pending WHERE id=? AND attempt=?",
                         (row_id, attempt)).fetchone()
        db.execute("DELETE FROM pending WHERE id=? AND attempt=?", (row_id, attempt))
        if row and result.get('success'):
            db.execute("""
                UPDATE pending SET passed=1 WHERE channel=? AND destination=? AND leased=0 AND attempt>0
            """, (row['channel'], row['destination']))
            _wake(db, row['channel'], row['destination'], now)


def deliver(channel, destination, target, event, payload, send):
    """Save a text snapshot before sending. Only the live call needs the attachment."""
    try:
        row_id = _enqueue(channel, destination, target, event, payload)
    except (OSError, sqlite3.Error, TypeError, ValueError):
        logger.exception("Cannot queue %s event, attempting direct delivery", channel)
        return send()
    if row_id is None:
        return {'success': False, 'queued': True, 'message': 'Queued with earlier events'}

    result = send()
    try:
        _finish(row_id, 1, result)
    except sqlite3.Error:
        logger.exception("Could not record delivery of notification %s", row_id)
    return result


def _replay(app, handler, row):
    try:
        stamp = datetime.fromtimestamp(row['created'], timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
        with app.app_context():
            return handler(row, json.loads(row['payload']), stamp)
    except Exception as exc:
        # A failed lookup does not mean the user disabled the route.
        logger.warning("Cannot replay %s event %s (%s)", row['channel'], row['id'], type(exc).__name__)
        return {'retryable': True}


def _drain(app, channel, handler):
    """Try every waiting event of one destination once; return False when none is due."""
    row_ids = _due_events(channel)
    for row_id in row_ids:
        row = _claim(row_id)
        if row is not None:
            # The claim has committed, so network I/O holds no queue lock.
            _finish(row_id, row['attempt'], _replay(app, handler, row))
    return bool(row_ids)


def start_worker(app, handlers):
    """Start one thread per channel, so an unreachable one does not delay the others."""
    def run(channel, handler):
        while True:
            try:
                if _drain(app, channel, handler):
                    continue
            except Exception:
                logger.exception("Notification outbox processing failed")
            time.sleep(POLL_SECONDS)

    for channel, handler in handlers.items():
        Thread(target=run, args=(channel, handler), name=f'notification-outbox-{channel}', daemon=True).start()
