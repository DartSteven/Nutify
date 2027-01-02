"""Decide when a report schedule is due in its own timezone."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytz


def parse_time(value) -> tuple[int, int]:
    """Return the hour and minute of a HH:MM text, or raise ValueError."""
    parsed = datetime.strptime(str(value or '').strip(), '%H:%M')
    return parsed.hour, parsed.minute


def parse_days(value) -> list[int]:
    """Return the chosen weekdays (0 is Sunday); an empty list means every day."""
    parts = value if isinstance(value, (list, tuple)) else str(value or '').split(',')
    return sorted({int(part) for part in parts if str(part).strip() in set('0123456')})


def run_at(day: date, time_text: str, timezone):
    """Return the UTC instant of a local wall-clock time on one day.

    A time skipped by daylight saving runs one hour later; a repeated one runs once.
    """
    hour, minute = parse_time(time_text)
    return timezone.localize(datetime(day.year, day.month, day.day, hour, minute)).astimezone(pytz.UTC)


def is_due(time_text: str, days: list[int], timezone, start: datetime, end: datetime) -> bool:
    """Return whether the schedule falls in the interval (start, end]."""
    day = start.astimezone(timezone).date()
    last_day = end.astimezone(timezone).date()
    while day <= last_day:
        weekday = day.isoweekday() % 7
        if (not days or weekday in days) and start < run_at(day, time_text, timezone) <= end:
            return True
        day += timedelta(days=1)
    return False


def utc_time_to_local(time_text: str, saved_at: datetime, timezone) -> str:
    """Recover the wall-clock time behind a UTC time saved on a given date."""
    hour, minute = parse_time(time_text)
    saved = pytz.UTC.localize(datetime(saved_at.year, saved_at.month, saved_at.day, hour, minute))
    return saved.astimezone(timezone).strftime('%H:%M')
