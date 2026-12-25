"""Electricity price by season, weekday, time of day and day type."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from core.settings.feature_store import get_feature, set_feature


_FEATURE = 'electricity_tariff'
_MAX_RULES = 48
_MAX_SPECIAL_DAYS = 800
_MINUTES_PER_DAY = 1440


def _minutes(value: object) -> int:
    hours, _, minutes = str(value or '').strip().partition(':')
    if not (hours.isdigit() and minutes.isdigit()):
        raise ValueError('Times must use the form HH:MM')
    total = int(hours) * 60 + int(minutes)
    if int(minutes) > 59 or total > _MINUTES_PER_DAY:
        raise ValueError('Times must be between 00:00 and 24:00')
    return total % _MINUTES_PER_DAY


def _numbers(value: object, low: int, high: int, label: str) -> List[int]:
    if value in (None, ''):
        return []
    if not isinstance(value, list) or any(isinstance(item, bool) or not isinstance(item, int) for item in value):
        raise ValueError(f'{label} must be a list of numbers')
    if any(item < low or item > high for item in value):
        raise ValueError(f'{label} must be between {low} and {high}')
    return sorted(set(value))


def _day_type(value: object) -> str:
    text = str(value or '').strip().lower()
    if len(text) > 40:
        raise ValueError('Day types must contain at most 40 characters')
    return text


def _price(value: object) -> float:
    try:
        price = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('Each period needs a price') from exc
    if not 0 <= price < 1_000_000:
        raise ValueError('Prices must be zero or greater')
    return price


def normalize_tariff(payload: object) -> Dict[str, object]:
    """Validate a tariff document and return its stored form."""
    if not isinstance(payload, dict):
        raise ValueError('A JSON object is required')
    rules = payload.get('rules') or []
    days = payload.get('special_days') or {}
    if not isinstance(rules, list) or not isinstance(days, dict):
        raise ValueError('Periods must be a list and special days an object')
    if len(rules) > _MAX_RULES or len(days) > _MAX_SPECIAL_DAYS:
        raise ValueError(f'At most {_MAX_RULES} periods and {_MAX_SPECIAL_DAYS} special days are supported')

    normalized_rules = []
    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError('Each period must be an object')
        start, end = _minutes(rule.get('start', '00:00')), _minutes(rule.get('end', '00:00'))
        normalized_rules.append({
            'name': str(rule.get('name') or '').strip()[:80],
            'price': _price(rule.get('price')),
            'months': _numbers(rule.get('months'), 1, 12, 'Months'),
            'weekdays': _numbers(rule.get('weekdays'), 0, 6, 'Weekdays'),
            'start': f'{start // 60:02d}:{start % 60:02d}',
            'end': f'{end // 60:02d}:{end % 60:02d}',
            'day_type': _day_type(rule.get('day_type')),
        })

    normalized_days = {}
    for day, day_type in days.items():
        try:
            key = date.fromisoformat(str(day)).isoformat()
        except ValueError as exc:
            raise ValueError('Special days must use the form YYYY-MM-DD') from exc
        if _day_type(day_type):
            normalized_days[key] = _day_type(day_type)
    return {
        'enabled': bool(payload.get('enabled')),
        'rules': normalized_rules,
        'special_days': dict(sorted(normalized_days.items())),
    }


class Tariff:
    """Price lookup. The first matching period wins, otherwise the base price applies."""

    def __init__(self, base_price: float, document: Optional[Dict[str, object]] = None):
        document = document or {}
        self.base_price = max(0.0, float(base_price))
        self._rules = [
            {**rule, 'start': _minutes(rule['start']), 'end': _minutes(rule['end'])}
            for rule in (document.get('rules') or [])
        ] if document.get('enabled') else []
        self._special_days = document.get('special_days') or {}
        self._boundaries = sorted({0, *(rule[edge] for rule in self._rules for edge in ('start', 'end'))})

    @property
    def active(self) -> bool:
        return bool(self._rules)

    def rule_at(self, local: datetime) -> Optional[Dict[str, object]]:
        minute = local.hour * 60 + local.minute
        day_type = self._special_days.get(local.date().isoformat(), '') if self._special_days else ''
        for rule in self._rules:
            start, end = rule['start'], rule['end']
            if start < end:
                in_time = start <= minute < end
            else:
                # Equal limits cover the whole day, a later start passes midnight.
                in_time = start == end or minute >= start or minute < end
            if (
                in_time
                and (not rule['months'] or local.month in rule['months'])
                and (not rule['weekdays'] or local.weekday() in rule['weekdays'])
                and (not rule['day_type'] or rule['day_type'] == day_type)
            ):
                return rule
        return None

    def price_at(self, local: datetime) -> float:
        rule = self.rule_at(local) if self._rules else None
        return self.base_price if rule is None else rule['price']

    def next_boundary(self, local: datetime) -> datetime:
        """Next local time at which the price may change."""
        midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
        minute = local.hour * 60 + local.minute
        following = next((item for item in self._boundaries if item > minute), _MINUTES_PER_DAY)
        return midnight + timedelta(minutes=following)

    def average_price(self, start: datetime, end: datetime) -> float:
        """Time-weighted price of a local interval that may cross price changes."""
        if not self._rules or end <= start:
            return self.price_at(start)
        cursor, weighted = start, 0.0
        while cursor < end:
            step = min(self.next_boundary(cursor), end)
            weighted += self.price_at(cursor) * (step - cursor).total_seconds()
            cursor = step
        return weighted / (end - start).total_seconds()


def get_tariff_document(target_id: int) -> Dict[str, object]:
    stored = get_feature(_FEATURE, target_id, default=None)
    return stored if isinstance(stored, dict) else {'enabled': False, 'rules': [], 'special_days': {}}


def save_tariff_document(target_id: int, payload: object) -> Dict[str, object]:
    document = normalize_tariff(payload)
    set_feature(_FEATURE, document, target_id)
    return document


def load_tariff(target_id: Optional[int], base_price: float) -> Tariff:
    return Tariff(base_price, get_tariff_document(target_id) if target_id else None)
