"""Build the home page overview of one UPS from its stored history."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import pytz
from sqlalchemy import func

from core.db.ups import db
from core.multi_nut import domain_proxy
from core.multi_nut.analytics import get_powerflow_settings
from core.multi_nut.rollups import load_rollup_history
from core.options.operations_runtime import (
    compute_co2_kg,
    compute_cost,
    compute_energy_wh,
    compute_realpower_watts,
)
from core.options.tariff import get_tariff_document, load_tariff

from .event_days import (
    count_events,
    cut_summary,
    days_with_events,
    first_calendar_day,
    power_cuts,
)


_CACHE_SECONDS = 60.0
_CACHE: Dict[int, Tuple[float, tuple, Dict[str, object]]] = {}
_POWER_METRICS = ('ups_realpower', 'ups_power', 'ups_load', 'ups_realpower_nominal')
_TODAY_METRICS = (*_POWER_METRICS, 'battery_charge', 'battery_runtime', 'input_voltage')
_ENERGY_DAYS = 30
_LOAD_DAYS = 7
_CALENDAR_MONTHS = 6
_TODAY_STEP_MINUTES = 10


def _midnight(day, tz) -> datetime:
    return tz.localize(datetime.combine(day, datetime.min.time()))


def _utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return pytz.UTC.localize(value) if value.tzinfo is None else value.astimezone(pytz.UTC)


class _Source:
    """History of one target, with its power formula and prices applied."""

    def __init__(self, target_id: int, tz, tariff):
        self.target_id = target_id
        self.tz = tz
        self.tariff = tariff
        self.nominal = domain_proxy._default_nominal_power()

    def watts(self, metrics: Dict[str, object]) -> float:
        return compute_realpower_watts(metrics, target_id=self.target_id, nominal_default=self.nominal)

    def rows(self, granularity: str, start: datetime, end: datetime, metrics) -> List[Dict[str, object]]:
        rows = load_rollup_history(
            self.target_id,
            granularity=granularity,
            start_utc=start.astimezone(pytz.UTC),
            end_utc=end.astimezone(pytz.UTC),
            metric_names=metrics,
        )
        return [row for row in rows if row['_sample_count'] > 0]

    def energy_and_cost(self, row: Dict[str, object], minutes: int) -> Tuple[float, float]:
        """Energy in Wh and cost of a bucket. Its samples are the measured minutes."""
        local = row['_timestamp'].astimezone(self.tz)
        hours = min(row['_sample_count'], minutes) / 60.0
        energy = compute_energy_wh(self.watts(row), hours, target_id=self.target_id)
        price = self.tariff.average_price(local, local + timedelta(minutes=minutes))
        return energy, compute_cost(energy, price, target_id=self.target_id)

    def peak_watts(self, start: datetime, end: datetime) -> Optional[float]:
        """Highest one-minute average between two moments."""
        Rollup = db.ModelClasses.UPSMonitorRollup
        highest = db.session.query(*(func.max(getattr(Rollup, name)) for name in _POWER_METRICS)).filter(
            Rollup.target_id == self.target_id,
            Rollup.granularity == 'minute',
            Rollup.bucket_start_utc >= start.astimezone(pytz.UTC),
            Rollup.bucket_start_utc < end.astimezone(pytz.UTC),
        ).one()
        metrics = dict(zip(_POWER_METRICS, highest))
        if metrics['ups_realpower'] is None and metrics['ups_load'] is None:
            return None
        return round(self.watts(metrics), 1)


def _build_today(source: _Source, midnight: datetime, now: datetime, co2_factor: float) -> Dict[str, object]:
    rows = source.rows('minute', midnight, now, _TODAY_METRICS)
    fields = ('battery_charge', 'battery_runtime', 'input_voltage')
    steps: Dict[datetime, Dict[str, List[float]]] = {}
    bands: Dict[Tuple[str, float], List[float]] = {}
    energy_wh = cost = 0.0
    peak: Optional[Tuple[float, datetime]] = None
    voltages: List[float] = []

    for row in rows:
        local = row['_timestamp'].astimezone(source.tz)
        watts = source.watts(row)
        energy, price = source.energy_and_cost(row, 1)
        energy_wh += energy
        cost += price
        rule = source.tariff.rule_at(local)
        band = bands.setdefault((rule['name'] if rule else '', source.tariff.price_at(local)), [0.0, 0.0])
        band[0] += energy
        band[1] += price
        if peak is None or watts > peak[0]:
            peak = (watts, local)
        if row['input_voltage'] is not None:
            voltages.append(row['input_voltage'])

        step = local.replace(minute=local.minute - local.minute % _TODAY_STEP_MINUTES, second=0, microsecond=0)
        values = steps.setdefault(step, {'watts': [], **{field: [] for field in fields}})
        values['watts'].append(watts)
        for field in fields:
            if row[field] is not None:
                values[field].append(row[field])

    return {
        'series': [
            {
                'timestamp': int(step.timestamp() * 1000),
                **{key: round(sum(items) / len(items), 2) if items else None for key, items in values.items()},
            }
            for step, values in sorted(steps.items())
        ],
        'measured_minutes': len(rows),
        'energy_wh': round(energy_wh, 2),
        'cost': round(cost, 4),
        'co2_kg': round(compute_co2_kg(energy_wh, co2_factor, target_id=source.target_id), 4),
        'peak_watts': round(peak[0], 1) if peak else None,
        'peak_at': int(peak[1].timestamp() * 1000) if peak else None,
        'voltage_min': round(min(voltages), 1) if voltages else None,
        'voltage_max': round(max(voltages), 1) if voltages else None,
        'bands': [
            {'name': name, 'price': price, 'energy_wh': round(values[0], 2), 'cost': round(values[1], 4)}
            for (name, price), values in bands.items()
        ],
    }


def _build_days(source: _Source, today, now: datetime) -> Tuple[List[Dict[str, object]], List[Dict[str, object]]]:
    """Energy per day and average load per hour of the last days."""
    first_day = today - timedelta(days=_ENERGY_DAYS - 1)
    energy: Dict[object, List[float]] = {}
    loads: Dict[object, List[Optional[float]]] = {
        today - timedelta(days=offset): [None] * 24 for offset in range(_LOAD_DAYS - 1, -1, -1)
    }
    for row in source.rows('hour', _midnight(first_day, source.tz), now, _POWER_METRICS):
        local = row['_timestamp'].astimezone(source.tz)
        day = energy.setdefault(local.date(), [0.0, 0.0])
        for index, value in enumerate(source.energy_and_cost(row, 60)):
            day[index] += value
        if local.date() in loads and row['ups_load'] is not None:
            loads[local.date()][local.hour] = round(row['ups_load'], 1)

    days = []
    for offset in range(_ENERGY_DAYS):
        day = first_day + timedelta(days=offset)
        values = energy.get(day)
        days.append({
            'date': day.isoformat(),
            'energy_wh': round(values[0], 2) if values else None,
            'cost': round(values[1], 4) if values else None,
        })
    return days, [{'date': day.isoformat(), 'hours': hours} for day, hours in loads.items()]


def _load_events(target_id: int, start: datetime) -> List[Tuple[datetime, str]]:
    UPSEvent = db.ModelClasses.UPSEvent
    rows = db.session.query(UPSEvent.timestamp_utc, UPSEvent.event_type).filter(
        UPSEvent.target_id == target_id,
        UPSEvent.timestamp_utc >= start.astimezone(pytz.UTC),
    ).order_by(UPSEvent.timestamp_utc.asc(), UPSEvent.id.asc()).all()
    return [(_utc(moment), str(event_type or '').upper()) for moment, event_type in rows if moment]


def _history_bounds(target_id: int, since: datetime) -> Tuple[Optional[datetime], int, Optional[float]]:
    """First stored minute, measured minutes and best runtime since a moment."""
    Rollup = db.ModelClasses.UPSMonitorRollup
    scope = (Rollup.target_id == target_id, Rollup.granularity == 'minute')
    first = db.session.query(func.min(Rollup.bucket_start_utc)).filter(*scope).scalar()
    minutes, runtime = db.session.query(func.count(Rollup.id), func.max(Rollup.battery_runtime)).filter(
        *scope, Rollup.bucket_start_utc >= since.astimezone(pytz.UTC),
    ).one()
    return _utc(first), int(minutes or 0), runtime


def _next_price(tariff, now: datetime) -> Optional[Dict[str, object]]:
    """First price change of the coming day."""
    if not tariff.active:
        return None
    current = (tariff.rule_at(now) or {}).get('name'), tariff.price_at(now)
    moment = now
    while moment < now + timedelta(days=1):
        moment = tariff.next_boundary(moment)
        rule = tariff.rule_at(moment)
        following = (rule or {}).get('name'), tariff.price_at(moment)
        if following != current:
            return {'name': following[0] or '', 'price': following[1], 'time': moment.strftime('%H:%M')}
    return None


def build_overview(target_id: int, fallback_tz) -> Dict[str, object]:
    """Return the overview of one target, cached for a short time."""
    prices = (*get_powerflow_settings(target_id=target_id), repr(get_tariff_document(target_id)))
    cached = _CACHE.get(target_id)
    if cached and cached[0] > time.monotonic() and cached[1] == prices:
        return cached[2]

    currency, base_price, co2_factor, _ = prices
    tz = domain_proxy._resolve_target_timezone(target_id, fallback_tz)
    now = datetime.now(tz)
    today = now.date()
    tariff = load_tariff(target_id, base_price)
    source = _Source(target_id, tz, tariff)

    calendar_start = first_calendar_day(today, _CALENDAR_MONTHS)
    month_start = _midnight(today - timedelta(days=_ENERGY_DAYS - 1), tz)
    week_start = _midnight(today - timedelta(days=6), tz)
    previous_start = _midnight(today - timedelta(days=13), tz)
    events = _load_events(target_id, _midnight(calendar_start, tz))
    cuts = power_cuts(events)
    first_data, measured_minutes, best_runtime = _history_bounds(target_id, month_start)
    days, week_load = _build_days(source, today, now)
    rule = tariff.rule_at(now)

    def week(start: datetime, end: datetime, rows) -> Dict[str, object]:
        measured = [row for row in rows if row['energy_wh'] is not None]
        return {
            'days': len(measured),
            'energy_wh': round(sum(row['energy_wh'] for row in measured), 2),
            'cost': round(sum(row['cost'] for row in measured), 4),
            'peak_watts': source.peak_watts(start, end),
            'events': count_events(events, start, end),
        }

    payload = {
        'timezone': tz.zone,
        'currency_symbol': domain_proxy._currency_symbol(currency),
        'today': _build_today(source, _midnight(today, tz), now, co2_factor),
        'rate': {
            'name': rule['name'] if rule else '',
            'price': tariff.price_at(now),
            'time_of_use': tariff.active,
            'next': _next_price(tariff, now),
        },
        'days': days,
        'week_load': week_load,
        'this_week': week(week_start, now, days[-7:]),
        'previous_week': week(previous_start, week_start, days[-14:-7]),
        'peak_watts': source.peak_watts(month_start, now),
        'best_runtime': best_runtime,
        'measured_seconds': measured_minutes * 60,
        'cuts': cut_summary(cuts, month_start, now),
        'last_cut': {
            'begin': cuts[-1]['begin'].isoformat(),
            'seconds': round((cuts[-1]['end'] - cuts[-1]['begin']).total_seconds()) if cuts[-1]['end'] else None,
        } if cuts else None,
        'calendar': {
            'from': calendar_start.isoformat(),
            'to': today.isoformat(),
            'first_data': first_data.astimezone(tz).date().isoformat() if first_data else None,
            'days': days_with_events(events, tz),
        },
    }
    _CACHE[target_id] = (time.monotonic() + _CACHE_SECONDS, prices, payload)
    return payload


def forget_overview(target_id: int) -> None:
    """Drop the cached result when the target is deleted."""
    _CACHE.pop(target_id, None)
