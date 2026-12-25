"""Completion tracking for UPS battery self-tests."""

from __future__ import annotations

from typing import Mapping

RESULT_KEY = 'ups.test.result'
_RUNNING_MARKERS = ('in progress', 'inprogress', 'running')
_FINISHED_PREFIXES = ('done', 'aborted', 'error', 'passed', 'failed')
_TEST_STATUS_TOKENS = {'TEST', 'CAL'}


class BatteryTestTracker:
    """Decide when the test that was just started has finished.

    ``ups.test.result`` keeps the previous outcome until the driver refreshes
    it, so a finished-looking value only counts after it changed or after the
    test was seen running.
    """

    def __init__(self, baseline: Mapping[str, str]):
        self._baseline_result = self._result(baseline)
        self._seen_running = False

    @staticmethod
    def _result(status: Mapping[str, str]) -> str:
        return str(status.get(RESULT_KEY) or '').strip().lower()

    @classmethod
    def _is_running(cls, status: Mapping[str, str]) -> bool:
        tokens = set(str(status.get('ups.status') or '').upper().split())
        result = cls._result(status)
        return bool(tokens & _TEST_STATUS_TOKENS) or any(marker in result for marker in _RUNNING_MARKERS)

    def is_finished(self, status: Mapping[str, str]) -> bool:
        """Record one poll and return True once the started test has ended."""
        if self._is_running(status):
            self._seen_running = True
            return False
        result = self._result(status)
        return result.startswith(_FINISHED_PREFIXES) and (
            self._seen_running or result != self._baseline_result
        )
