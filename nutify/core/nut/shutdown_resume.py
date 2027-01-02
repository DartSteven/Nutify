"""Restore the protection when this machine is still on after a forced shutdown.

upsmon ends after it has asked for the shutdown, and the local server keeps the
"FSD" state until it is restarted. A machine that stays on, such as a container,
would remain without protection when the mains is back.
"""

from __future__ import annotations

import time
from typing import Optional

from core.logger import system_logger as logger
from core.nut.local_recovery import manages_ups, run_nut_command
from core.nut.processes import is_running
from core.settings import NUT_START_MONITOR_CMD, NUT_START_SERVER_CMD, NUT_STOP_SERVER_CMD

# Other machines on the same UPS must have finished their own shutdown by then.
STEADY_MAINS_SECONDS = 120


class ShutdownResume:
    """Follow the status of one UPS and act once after a forced shutdown."""

    def __init__(self):
        self._shutdown_possible = False
        self._mains_since: Optional[float] = None

    def update(self, status: str, host: str) -> bool:
        """Read one status and return whether upsmon was started again."""
        flags = set(str(status or '').upper().split())
        if 'OL' not in flags or flags & {'OB', 'LB'}:
            self._shutdown_possible = self._shutdown_possible or bool(flags & {'OB', 'LB', 'FSD'})
            self._mains_since = None
            return False
        forced = 'FSD' in flags
        if not (self._shutdown_possible or forced):
            return False
        now = time.monotonic()
        if self._mains_since is None:
            self._mains_since = now
        if now - self._mains_since < STEADY_MAINS_SECONDS:
            return False
        if is_running(['upsmon']):
            self._shutdown_possible = False
            return False
        if forced and not self._clear_forced_state(host):
            return False
        logger.warning("This machine is still on after a forced shutdown: starting upsmon again")
        if not run_nut_command(NUT_START_MONITOR_CMD, 'start upsmon'):
            self._mains_since = now
            return False
        self._shutdown_possible = False
        return True

    @staticmethod
    def _clear_forced_state(host: str) -> bool:
        """Restart the local server; the state of a remote one is not ours to clear."""
        if not manages_ups(host):
            return False
        run_nut_command(NUT_STOP_SERVER_CMD, 'stop the NUT server')
        for _attempt in range(10):
            if not is_running(['upsd']):
                break
            time.sleep(0.5)
        return run_nut_command(NUT_START_SERVER_CMD, 'start the NUT server')
