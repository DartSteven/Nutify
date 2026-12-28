"""UPS event codes shared by detection, storage and notification settings."""

from __future__ import annotations

from typing import Optional


# States that begin and end; the end event is the same code prefixed by "NOT".
STATUS_EVENTS = ('OFF', 'OVER', 'BYPASS', 'ALARM', 'CAL', 'ECO', 'TRIM', 'BOOST')
STATUS_END_EVENTS = {f'NOT{code}': code for code in STATUS_EVENTS}

# Each entry is one row in the notification settings. A status event row also
# covers the matching end event.
NOTIFICATION_EVENT_TYPES = (
    'ONLINE',
    'ONBATT',
    'LOWBATT',
    'COMMOK',
    'COMMBAD',
    'SHUTDOWN',
    'FSD',
    'REPLBATT',
    'NOCOMM',
    'NOPARENT',
    *STATUS_EVENTS,
)

# These are always notified at once.
CRITICAL_EVENTS = ('LOWBATT', 'SHUTDOWN', 'FSD')

_ALIASES = {'OVERLOAD': 'OVER', 'NOTOVERLOAD': 'NOTOVER'}


def normalize_event_code(event_type: Optional[str]) -> str:
    raw = str(event_type or '').strip().upper()
    return _ALIASES.get(raw, raw) or 'UNKNOWN'


def setting_event_type(event_type: Optional[str]) -> str:
    """Return the notification settings row that governs an event."""
    code = normalize_event_code(event_type)
    return STATUS_END_EVENTS.get(code, code)
