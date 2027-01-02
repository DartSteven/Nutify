"""Watch the connection to the primary UPS and recover the local NUT programs."""

import subprocess
import threading
import time
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

import pytz

from core.db.ups.utils import ups_config
from core.logger import system_logger as logger
from core.settings import UPSC_BIN

CHECK_INTERVAL_SECONDS = 30
FAST_RETRIES = 5
FAST_RETRY_SECONDS = 5
SLOW_RETRY_SECONDS = 60
RECOVERY_MAX_WAIT_SECONDS = 300


class ConnectionMonitor:
    """Check the primary UPS at intervals and keep the state of the connection."""

    def __init__(self):
        self._state_lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._connected = True
        self._lost_at: Optional[datetime] = None
        self._last_success: Optional[datetime] = None
        self._attempts = 0
        self._recoveries = 0
        self._next_recovery = 0.0
        self._shutdown_resume = None

    def start_monitoring(self) -> bool:
        """Start the background check, once."""
        with self._state_lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, daemon=True, name='UPS-Connection-Monitor')
                self._thread.start()
                logger.info("UPS connection monitor started")
        return True

    def _run(self) -> None:
        while True:
            try:
                wait = self.check_once()
            except Exception as exc:
                logger.error("UPS connection check failed: %s", exc, exc_info=True)
                wait = CHECK_INTERVAL_SECONDS
            time.sleep(wait)

    def check_once(self) -> int:
        """Check the connection, recover when possible, and return the seconds to the next check."""
        if not ups_config.is_initialized():
            ups_config.load_from_database()
        name, host = ups_config.name, ups_config.host
        if not name or not host:
            return CHECK_INTERVAL_SECONDS

        reachable, answer = self._query(name, host)
        if reachable:
            self._mark_connected()
            self._resume_after_shutdown(answer, host)
            return CHECK_INTERVAL_SECONDS
        attempts = self._mark_failed(answer)
        self._recover(name, host, answer)
        return FAST_RETRY_SECONDS if attempts <= FAST_RETRIES else SLOW_RETRY_SECONDS

    @staticmethod
    def _query(name: str, host: str) -> Tuple[bool, str]:
        """Return whether the UPS answered, with its status or the error."""
        try:
            result = subprocess.run(
                [UPSC_BIN, f'{name}@{host}', 'ups.status'], capture_output=True, text=True, timeout=5,
            )
        except subprocess.TimeoutExpired:
            return False, 'the NUT server did not answer in time'
        except OSError as exc:
            return False, str(exc)
        reachable = result.returncode == 0
        return reachable, (result.stdout if reachable else result.stderr).strip()

    def _mark_connected(self) -> None:
        with self._state_lock:
            now = datetime.now(pytz.UTC)
            if not self._connected:
                logger.info("UPS connection restored after %s", now - self._lost_at if self._lost_at else 'a failure')
            self._connected = True
            self._lost_at = None
            self._last_success = now
            self._attempts = 0
            self._recoveries = 0
            self._next_recovery = 0.0

    def _mark_failed(self, error: str) -> int:
        with self._state_lock:
            if self._connected:
                self._connected = False
                self._lost_at = datetime.now(pytz.UTC)
                logger.warning("UPS connection lost: %s", error)
            self._attempts += 1
            return self._attempts

    def _recover(self, name: str, host: str, error: str) -> None:
        """Restart local programs, waiting longer after each attempt. A remote server is left alone."""
        from core.nut.local_recovery import manages_ups, recover

        if time.monotonic() < self._next_recovery or not manages_ups(host):
            return
        if recover(name, error):
            self._recoveries += 1
            wait = min(RECOVERY_MAX_WAIT_SECONDS, 15 * 2 ** min(self._recoveries, 5))
            self._next_recovery = time.monotonic() + wait

    def _resume_after_shutdown(self, status: str, host: str) -> None:
        from core.nut.shutdown_resume import ShutdownResume

        if self._shutdown_resume is None:
            self._shutdown_resume = ShutdownResume()
        self._shutdown_resume.update(status, host)

    def is_connected(self) -> bool:
        """Return whether the last check reached the UPS."""
        with self._state_lock:
            return self._connected

    def get_status(self) -> Dict[str, Any]:
        """Return the state of the connection."""
        with self._state_lock:
            return {
                'connected': self._connected,
                'recovery_attempts': self._attempts,
                'last_successful_check': self._last_success,
                'connection_lost_time': self._lost_at,
            }


connection_monitor = ConnectionMonitor()


def is_ups_connected() -> bool:
    """Return whether the last check reached the UPS."""
    return connection_monitor.is_connected()


def start_connection_monitoring() -> bool:
    """Start the background check of the UPS connection."""
    return connection_monitor.start_monitoring()


def get_ups_connection_status() -> Dict[str, Any]:
    """Return the state of the UPS connection."""
    return connection_monitor.get_status()
