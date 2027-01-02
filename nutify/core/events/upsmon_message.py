"""Read the UPS name and the event from a NOTIFYCMD call.

``upsmon`` passes both in the environment (UPSNAME and NOTIFYTYPE). The
arguments are read for manual calls and for scripts that do not set them.
"""

from __future__ import annotations

import re
from typing import Mapping, Optional, Sequence, Tuple

from core.notifications.cards import EVENT_CATALOG
from core.notifications.event_types import normalize_event_code

_KNOWN_EVENTS = frozenset(EVENT_CATALOG) - {'UNKNOWN'}

# Most specific texts first: "no longer" variants precede the state they end.
_MESSAGES = tuple((re.compile(pattern, re.IGNORECASE), event) for pattern, event in (
    (r'parent process', 'NOPARENT'),
    (r'forced shutdown', 'FSD'),
    (r'shutdown in progress|shutdown proceeding|was shutdown by', 'SHUTDOWN'),
    (r'battery needs (?:to be replaced|replacing|replacement)|needs battery replacement', 'REPLBATT'),
    (r'low battery|battery is low', 'LOWBATT'),
    (r'communications? (?:with ups \S+ )?(?:restored|established)', 'COMMOK'),
    (r'communications? (?:with ups \S+ )?lost', 'COMMBAD'),
    (r'no communication|is unavailable', 'NOCOMM'),
    (r'on battery', 'ONBATT'),
    (r'on line power|online', 'ONLINE'),
))
_UPS_NAME = re.compile(r'\bUPS\s+([^\s:]+(?::\d+)?)', re.IGNORECASE)


def _known_event(value: str) -> Optional[str]:
    event = normalize_event_code(value)
    return event if event in _KNOWN_EVENTS else None


def _from_arguments(arguments: Sequence[str]) -> Tuple[Optional[str], Optional[str]]:
    words = [str(argument).strip() for argument in arguments]
    if len(words) == 1:
        words = words[0].split()
    if len(words) == 2:
        for name, event in (words, reversed(words)):
            if _known_event(event) and not _known_event(name):
                return name, _known_event(event)

    message = ' '.join(words)
    event = next((event for pattern, event in _MESSAGES if pattern.search(message)), None)
    name = _UPS_NAME.search(message) if event else None
    # "UPS on battery" names no UPS.
    return (name.group(1) if name and '@' in name.group(1) else None), event


def parse_notification(arguments: Sequence[str], environment: Mapping[str, str]) -> Tuple[Optional[str], Optional[str]]:
    """Return the UPS name and the event; either may be missing.

    upsmon reports its own shutdown and the loss of its parent process without
    a UPS name.
    """
    name, event = _from_arguments(arguments)
    return (
        str(environment.get('UPSNAME') or '').strip() or name,
        _known_event(environment.get('NOTIFYTYPE') or '') or event,
    )
