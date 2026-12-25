"""Power cuts and event days, computed from the stored UPS events."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional, Tuple


POWER_CUT = 'ONBATT'
POWER_BACK = 'ONLINE'
_WARNINGS = {
    'LOWBATT', 'COMMBAD', 'NOCOMM', 'NOPARENT', 'REPLBATT', 'SHUTDOWN', 'FSD', 'OFF', 'OVER', 'BYPASS', 'ALARM',
}
_ENDINGS = {POWER_BACK, 'COMMOK'}
_RANK = {'info': 1, 'warning': 2, 'cut': 3}

Event = Tuple[datetime, str]


def event_kind(event_type: str) -> Optional[str]:
    """Class of an event, or None for one that only ends an earlier event."""
    if event_type == POWER_CUT:
        return 'cut'
    if event_type in _WARNINGS:
        return 'warning'
    if event_type in _ENDINGS or event_type.startswith('NOT'):
        return None
    return 'info'


def power_cuts(events: Iterable[Event]) -> List[Dict[str, object]]:
    """Pair each power cut with the return of the mains. Events are in time order."""
    cuts: List[Dict[str, object]] = []
    for moment, event_type in events:
        is_open = bool(cuts) and cuts[-1]['end'] is None
        if event_type == POWER_CUT and not is_open:
            cuts.append({'begin': moment, 'end': None})
        elif event_type == POWER_BACK and is_open:
            cuts[-1]['end'] = moment
    return cuts


def cut_summary(cuts: List[Dict[str, object]], start: datetime, now: datetime) -> Dict[str, object]:
    """Number and total length of the cuts that touch the time from start to now."""
    touching = [cut for cut in cuts if (cut['end'] or now) >= start]
    seconds = sum(((cut['end'] or now) - max(cut['begin'], start)).total_seconds() for cut in touching)
    return {'count': len(touching), 'seconds': round(seconds)}


def days_with_events(events: Iterable[Event], tz) -> Dict[str, Dict[str, object]]:
    """Worst event class and number of events of each local day."""
    days: Dict[str, Dict[str, object]] = {}
    for moment, event_type in events:
        kind = event_kind(event_type)
        if kind is None:
            continue
        day = days.setdefault(moment.astimezone(tz).date().isoformat(), {'kind': kind, 'count': 0})
        day['count'] += 1
        if _RANK[kind] > _RANK[day['kind']]:
            day['kind'] = kind
    return days


def count_events(events: Iterable[Event], start: datetime, end: datetime) -> int:
    return sum(1 for moment, event_type in events if start <= moment < end and event_kind(event_type))


def first_calendar_day(today, months: int):
    """First day of the calendar that covers the given number of months."""
    day = today.replace(day=1)
    for _ in range(months - 1):
        day = (day - timedelta(days=1)).replace(day=1)
    return day
