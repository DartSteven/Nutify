"""Rejection of corrupt real-power samples before minute aggregation."""

from __future__ import annotations

from typing import Dict, List, Optional

_POWER_KEY = 'ups_realpower'
_LOAD_KEY = 'ups_load'
_SPIKE_RATIO = 4.0
_MIN_SPIKE_WATTS = 50.0
_LOAD_TOLERANCE_PERCENT = 1.0


def _number(sample: Dict[str, object], key: str) -> Optional[float]:
    value = sample.get(key)
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _is_spike(previous: Dict[str, object], sample: Dict[str, object], following: Dict[str, object]) -> bool:
    powers = [_number(item, _POWER_KEY) for item in (previous, sample, following)]
    loads = [_number(item, _LOAD_KEY) for item in (previous, sample, following)]
    if None in powers or None in loads:
        return False

    neighbour_power = max(powers[0], powers[2])
    neighbour_load = max(loads[0], loads[2])
    return (
        powers[1] - neighbour_power > _MIN_SPIKE_WATTS
        and powers[1] > neighbour_power * _SPIKE_RATIO
        and loads[1] <= neighbour_load + _LOAD_TOLERANCE_PERCENT
    )


def drop_power_spikes(samples: List[Dict[str, object]]) -> List[Dict[str, object]]:
    """Remove real power from isolated samples that the reported load contradicts.

    A driver can return one corrupt reading between two good ones. Real power
    then jumps for a single poll while the load percentage does not move. The
    other metrics of that sample are kept.
    """
    if len(samples) < 2:
        return samples

    cleaned = list(samples)
    last = len(samples) - 1
    for index, sample in enumerate(samples):
        previous = samples[index - 1] if index > 0 else samples[index + 1]
        following = samples[index + 1] if index < last else samples[index - 1]
        if _is_spike(previous, sample, following):
            cleaned[index] = {key: value for key, value in sample.items() if key != _POWER_KEY}
    return cleaned
