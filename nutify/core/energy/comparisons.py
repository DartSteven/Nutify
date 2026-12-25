"""Energy, cost, load and emissions of calendar periods, for comparison."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Dict, List, Tuple

import pytz

from core.multi_nut import domain_proxy
from core.multi_nut.analytics import get_powerflow_settings
from core.multi_nut.rollups import load_rollup_history
from core.options.operations_runtime import (
    compute_co2_kg,
    compute_cost,
    compute_energy_wh,
    compute_realpower_watts,
)
from core.options.tariff import load_tariff


_CACHE_SECONDS = 120.0
_CACHE: Dict[int, Tuple[float, tuple, Dict[str, object]]] = {}
_METRICS = ('ups_realpower', 'ups_power', 'ups_load', 'ups_realpower_nominal')


def calendar_periods(today) -> List[Tuple[str, object, object]]:
    """Return (key, first day, day after the last) for each compared period."""
    tomorrow = today + timedelta(days=1)
    week = today - timedelta(days=today.weekday())
    month = today.replace(day=1)
    previous_month = (month - timedelta(days=1)).replace(day=1)
    year = today.replace(month=1, day=1)
    previous_year = year.replace(year=year.year - 1)
    return [
        ('today', today, tomorrow),
        ('yesterday', today - timedelta(days=1), today),
        ('this_week', week, tomorrow),
        ('last_week', week - timedelta(days=7), week),
        ('this_month', month, tomorrow),
        ('last_month', previous_month, month),
        ('this_year', year, tomorrow),
        ('last_year', previous_year, year),
    ]


def _daily_totals(target_id: int, tz, first_day, tariff) -> Dict[object, List[float]]:
    """Sum energy, cost, load and samples per local day from the hourly history."""
    start = tz.localize(datetime.combine(first_day, datetime.min.time())).astimezone(pytz.UTC)
    rows = load_rollup_history(
        target_id,
        granularity='hour',
        start_utc=start,
        end_utc=datetime.now(pytz.UTC),
        metric_names=_METRICS,
    )
    nominal = domain_proxy._default_nominal_power()
    totals: Dict[object, List[float]] = {}
    for row in rows:
        samples = max(0, int(row.get('_sample_count') or 0))
        if not samples:
            continue
        local = row['_timestamp'].astimezone(tz)
        power = compute_realpower_watts(row, target_id=target_id, nominal_default=nominal)
        energy = compute_energy_wh(power, min(samples / 60.0, 1.0), target_id=target_id)
        price = tariff.average_price(local, local + timedelta(hours=1))
        day = totals.setdefault(local.date(), [0.0, 0.0, 0.0, 0.0])
        day[0] += energy
        day[1] += compute_cost(energy, price, target_id=target_id)
        load = row.get('ups_load')
        if load is not None:
            day[2] += float(load) * samples
            day[3] += samples
    return totals


def build_comparisons(target_id: int, fallback_tz) -> Dict[str, object]:
    prices = get_powerflow_settings(target_id=target_id)
    cached = _CACHE.get(target_id)
    if cached and cached[0] > time.monotonic() and cached[1] == prices:
        return cached[2]

    tz = domain_proxy._resolve_target_timezone(target_id, fallback_tz)
    currency, base_price, co2_factor = prices
    periods = calendar_periods(datetime.now(tz).date())
    first_day = min(start for _, start, _ in periods)
    totals = _daily_totals(target_id, tz, first_day, load_tariff(target_id, base_price))

    result = []
    for key, start, end in periods:
        days = [values for day, values in totals.items() if start <= day < end]
        energy = sum(values[0] for values in days)
        samples = sum(values[3] for values in days)
        result.append({
            'key': key,
            'from': start.isoformat(),
            'to': (end - timedelta(days=1)).isoformat(),
            'has_data': bool(days),
            'energy_wh': round(energy, 2),
            'cost': round(sum(values[1] for values in days), 4),
            'avg_load': round(sum(values[2] for values in days) / samples, 2) if samples else None,
            'co2_kg': round(compute_co2_kg(energy, co2_factor, target_id=target_id), 4),
        })
    payload = {
        'currency': currency,
        'currency_symbol': domain_proxy._currency_symbol(currency),
        'periods': result,
    }
    _CACHE[target_id] = (time.monotonic() + _CACHE_SECONDS, prices, payload)
    return payload


def forget_comparisons(target_id: int) -> None:
    """Drop the cached result after a price change or when the target is deleted."""
    _CACHE.pop(target_id, None)
