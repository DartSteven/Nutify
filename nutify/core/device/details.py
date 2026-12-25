"""Build the device details shown on the battery, power and information pages."""

from __future__ import annotations

import re
from typing import Dict, List, Optional


_OUTLET_RE = re.compile(r'^outlet\.((?:group\.)?\d+)\.(.+)$')
_CARD_SERIAL_RE = re.compile(r'\bSN:\s*([A-Za-z0-9][A-Za-z0-9-]{3,})')
_TIMER_RE = re.compile(r'^ups\.(delay|timer)\.(.+)$')


def _number(value: Optional[str]) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _flag(value: Optional[str]) -> Optional[bool]:
    normalized = str(value or '').strip().lower()
    if normalized in {'yes', 'on', 'true', '1', 'enabled'}:
        return True
    if normalized in {'no', 'off', 'false', '0', 'disabled'}:
        return False
    return None


def _first(variables: Dict[str, str], *names: str) -> str:
    return next((variables[name] for name in names if variables.get(name)), '')


def _fact(user_value: str, reported: str) -> Dict[str, str]:
    """Prefer the value entered by the user and keep the reported one visible."""
    return {
        'value': user_value or reported,
        'reported': reported,
        'source': 'user' if user_value else ('ups' if reported else 'unknown'),
    }


def build_outlets(variables: Dict[str, str]) -> List[Dict[str, object]]:
    """Collect numbered outlets and outlet groups."""
    grouped: Dict[str, Dict[str, str]] = {}
    for name, value in variables.items():
        match = _OUTLET_RE.match(name)
        if match:
            grouped.setdefault(match.group(1), {})[match.group(2)] = value

    outlets = []
    for number in sorted(grouped, key=lambda item: (item.startswith('group.'), int(item.rsplit('.', 1)[-1]))):
        fields = grouped[number]
        outlets.append({
            'key': f'outlet.{number}',
            'number': int(number.rsplit('.', 1)[-1]),
            'is_group': number.startswith('group.'),
            'name': fields.get('desc') or fields.get('name') or '',
            'on': _flag(fields.get('status')),
            'status': fields.get('status', ''),
            'switchable': _flag(fields.get('switchable')),
            'delay_shutdown': _number(fields.get('delay.shutdown')),
            'delay_start': _number(fields.get('delay.start')),
            'timer_shutdown': _number(fields.get('timer.shutdown')),
            'timer_start': _number(fields.get('timer.start')),
            'load': _number(fields.get('load')),
            'realpower': _number(fields.get('realpower')),
            'current': _number(fields.get('current')),
        })
    return outlets


def build_delays_and_timers(variables: Dict[str, str]) -> List[Dict[str, object]]:
    entries = []
    for name, value in sorted(variables.items()):
        match = _TIMER_RE.match(name)
        seconds = _number(value)
        if match and seconds is not None:
            entries.append({
                'variable': name,
                'kind': match.group(1),
                'action': match.group(2),
                'seconds': seconds,
                # NUT reports a negative timer while no countdown is active.
                'running': match.group(1) == 'timer' and seconds >= 0,
            })
    return entries


def build_details(variables: Dict[str, str], profile: Dict[str, str], online: bool) -> Dict[str, object]:
    description = _fact(profile['device_description'], _first(variables, 'device.description'))
    card_match = _CARD_SERIAL_RE.search(description['value'])
    return {
        'online': online,
        'status': variables.get('ups.status', ''),
        'battery': {
            'type': _fact(profile['battery_type'], _first(variables, 'battery.type', 'battery.chemistry')),
            'install_date': _fact(profile['battery_install_date'], _first(variables, 'battery.date')),
            'mfr_date': _fact(profile['battery_mfr_date'], _first(variables, 'battery.mfr.date')),
            'packs': variables.get('battery.packs', ''),
            'packs_bad': variables.get('battery.packs.bad', ''),
            'status': variables.get('battery.status', ''),
            'charger_type': variables.get('battery.charger.type', ''),
            'charger_status': variables.get('battery.charger.status', ''),
        },
        'self_test': {
            'result': variables.get('ups.test.result', ''),
            'date': variables.get('ups.test.date', ''),
        },
        'output': {
            'current': _number(variables.get('output.current')),
            'frequency': _number(variables.get('output.frequency')),
            'voltage': _number(variables.get('output.voltage')),
        },
        'card': {
            'description': description,
            'serial': _fact(profile['card_serial'], card_match.group(1) if card_match else ''),
        },
        'uptime_seconds': _number(_first(variables, 'device.uptime', 'ups.uptime')),
        'outlets': build_outlets(variables),
        'delays': build_delays_and_timers(variables),
        'profile': profile,
    }
