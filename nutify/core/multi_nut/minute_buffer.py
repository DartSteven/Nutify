"""Collect the samples of each target and give one averaged sample per minute."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from typing import Dict, List, Optional, Tuple

from .power_samples import drop_power_spikes


@dataclass
class _TargetBufferState:
    """In-memory per-target buffer used for minute-level DB aggregation."""
    minute_bucket: Optional[datetime] = None
    samples: List[Dict[str, object]] = field(default_factory=list)
    latest_raw_payload: Dict[str, object] = field(default_factory=dict)


class MinuteBuffer:
    """Collect per-poll samples and expose one aggregated snapshot per minute."""

    def __init__(self):
        self._lock = Lock()
        self._states: Dict[int, _TargetBufferState] = {}

    @staticmethod
    def _minute_floor(timestamp_utc: datetime) -> datetime:
        return timestamp_utc.replace(second=0, microsecond=0)

    @staticmethod
    def _to_float(value: object) -> Optional[float]:
        if isinstance(value, bool):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _state(self, target_id: int) -> _TargetBufferState:
        if target_id not in self._states:
            self._states[target_id] = _TargetBufferState()
        return self._states[target_id]

    def add_sample(
        self,
        target_id: int,
        timestamp_utc: datetime,
        metrics: Dict[str, object],
        raw_payload: Optional[Dict[str, object]] = None,
    ) -> None:
        with self._lock:
            state = self._state(target_id)
            if state.minute_bucket is None:
                state.minute_bucket = self._minute_floor(timestamp_utc)

            state.samples.append(dict(metrics or {}))
            state.latest_raw_payload = dict(raw_payload or {})

    def pop_completed_minute(
        self,
        target_id: int,
        now_utc: datetime,
    ) -> Optional[Tuple[datetime, Dict[str, object], Dict[str, object]]]:
        """
        Return one aggregated snapshot when minute bucket changes.

        A snapshot is returned only when at least one sample exists for the
        previous minute bucket.
        """
        with self._lock:
            state = self._state(target_id)
            current_bucket = self._minute_floor(now_utc)

            if state.minute_bucket is None:
                state.minute_bucket = current_bucket
                return None

            if current_bucket <= state.minute_bucket:
                return None

            completed_bucket = state.minute_bucket
            samples = list(state.samples)
            latest_raw_payload = dict(state.latest_raw_payload or {})

            state.minute_bucket = current_bucket
            state.samples = []
            state.latest_raw_payload = {}

        aggregated = self._aggregate_samples(samples)
        if not aggregated:
            return None
        return completed_bucket, aggregated, latest_raw_payload

    def _aggregate_samples(self, samples: List[Dict[str, object]]) -> Dict[str, object]:
        if not samples:
            return {}

        samples = drop_power_spikes(samples)
        sums: Dict[str, float] = {}
        counts: Dict[str, int] = {}
        latest_text_values: Dict[str, object] = {}
        latest_sample = samples[-1]

        for sample in samples:
            for key, value in (sample or {}).items():
                if key in {'target_id', 'target_name'}:
                    continue

                numeric_value = self._to_float(value)
                if numeric_value is not None:
                    sums[key] = sums.get(key, 0.0) + numeric_value
                    counts[key] = counts.get(key, 0) + 1
                    continue

                if value is None:
                    continue
                latest_text_values[key] = value

        aggregated: Dict[str, object] = {
            key: round(sums[key] / counts[key], 4)
            for key in sums.keys()
            if counts.get(key)
        }
        aggregated.update(latest_text_values)

        for passthrough_key in (
            'ups_status',
            'device_model',
            'device_serial',
            'device_mfr',
            'input_sensitivity',
            'battery_type',
            'battery_date',
            'battery_mfr_date',
        ):
            if passthrough_key in latest_sample and latest_sample.get(passthrough_key) is not None:
                aggregated[passthrough_key] = latest_sample.get(passthrough_key)

        return aggregated
