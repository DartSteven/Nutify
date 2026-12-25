"""Recognize the measurements among the variables a UPS reports."""

from __future__ import annotations

import re
from typing import Dict, List, Optional


# Final part of the variable name -> group, unit.
_MEASUREMENTS = (
    (re.compile(r'\.voltage$'), 'voltage', 'V'),
    (re.compile(r'\.current$'), 'current', 'A'),
    (re.compile(r'\.frequency$'), 'frequency', 'Hz'),
    (re.compile(r'\.realpower$'), 'power', 'W'),
    (re.compile(r'\.power$'), 'power', 'VA'),
    (re.compile(r'(?:^ups\.load|\.power\.percent)$'), 'load', '%'),
    (re.compile(r'\.efficiency$'), 'efficiency', '%'),
    (re.compile(r'\.temperature$'), 'temperature', '°C'),
    (re.compile(r'\.humidity$'), 'humidity', '%'),
)
TREND_GROUPS = tuple(dict.fromkeys(group for _, group, _ in _MEASUREMENTS))
_ACRONYMS = {'ups': 'UPS'}


def to_number(value) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float('inf') else None


def _label(name: str) -> str:
    words = name.replace('.', ' ').replace('realpower', 'real power').split()
    return ' '.join(_ACRONYMS.get(word, word if word[:1].isupper() else word.capitalize()) for word in words)


def discover_measurements(variables: Dict[str, str], groups) -> List[Dict[str, object]]:
    """List the reported variables that belong to the requested groups."""
    found = []
    for name, value in variables.items():
        current = to_number(value)
        # Outlet power has its own panel.
        if current is None or name.startswith(('outlet.', 'driver.')):
            continue
        for pattern, group, unit in _MEASUREMENTS:
            if group in groups and pattern.search(name):
                found.append({
                    'key': name,
                    'label': _label(name),
                    'group': group,
                    'unit': unit,
                    'current': current,
                })
                break
    return sorted(found, key=lambda item: (TREND_GROUPS.index(item['group']), item['key']))
