"""Analytics helpers for Multi-NUT dashboards."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import pytz
from flask import has_request_context

from core.db.ups import db
from core.logger import system_logger as logger
from core.options.operations_runtime import (
    compute_co2_kg,
    compute_cost,
    compute_energy_wh,
    compute_realpower_watts,
)
from core.options.tariff import load_tariff

from .long_history import load_hourly_history, load_status_changes
from .storage_core import get_monitoring_profile, list_targets
from .storage_snapshots import (
    extract_metric,
    get_latest_target_snapshot,
    infer_error_status,
    load_target_history,
    parse_iso_timestamp,
)
from core.numbers_util import to_float

# Longer periods are summarized by hour instead of reading every snapshot.
_SNAPSHOT_HOURS = 7 * 24



def _safe_int(value):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _extract_latest_metric(latest: Optional[Dict[str, object]], key: str):
    if not latest:
        return None
    return extract_metric(latest, key)


def _target_runtime_status(target: Dict[str, object], latest: Optional[Dict[str, object]], fallback: str) -> str:
    """Resolve effective target status with test-state fallback."""
    latest_status = _extract_latest_metric(latest, 'ups_status')
    if latest_status:
        latest_status = str(latest_status).strip()

    if target.get('last_test_status') is False:
        return infer_error_status(target.get('last_test_error'))

    if latest_status:
        return latest_status

    return str(fallback or 'UNKNOWN')


def _build_target_channels(target_id: int) -> Dict[str, bool]:
    mail_enabled = False
    ntfy_enabled = False
    telegram_enabled = False
    webhook_enabled = False

    try:
        if hasattr(db, 'ModelClasses') and hasattr(db.ModelClasses, 'NotificationSettings'):
            model = db.ModelClasses.NotificationSettings
            query = model.query
            if hasattr(model, 'target_id'):
                query = query.filter(model.target_id == int(target_id))
            rows = query.all()
            for row in rows:
                if bool(getattr(row, 'enabled', False)) and getattr(row, 'id_email', None):
                    mail_enabled = True
                if bool(getattr(row, 'ntfy_enabled', False)) and getattr(row, 'id_ntfy', None):
                    ntfy_enabled = True
                if bool(getattr(row, 'telegram_enabled', False)) and getattr(row, 'id_telegram', None):
                    telegram_enabled = True
                if bool(getattr(row, 'webhook_enabled', False)) and getattr(row, 'id_webhook', None):
                    webhook_enabled = True
    except Exception as exc:
        logger.debug(f"Could not resolve notification channels for target={target_id}: {exc}")

    return {
        'mail': mail_enabled,
        'ntfy': ntfy_enabled,
        'telegram': telegram_enabled,
        'webhook': webhook_enabled,
        'extranotifs': ntfy_enabled or telegram_enabled or webhook_enabled,
    }



def _resolve_powerflow_target_id(explicit_target_id: Optional[int] = None) -> Optional[int]:
    explicit = _safe_int(explicit_target_id)
    if explicit is not None:
        return explicit

    try:
        profile = str(get_monitoring_profile() or 'single').strip().lower()
    except Exception:
        profile = 'single'

    if profile != 'multi' or not has_request_context():
        return None

    # Local import avoids circular dependency:
    # analytics -> active_target -> storage -> analytics
    from .active_target import get_request_or_active_target_id

    return _safe_int(get_request_or_active_target_id())


def get_powerflow_settings(target_id: Optional[int] = None) -> Tuple[str, float, float]:
    """Get cost/emission settings for selected target scope."""
    currency = 'EUR'
    price_per_kwh = 0.25
    co2_factor = 0.4
    scoped_target_id = _resolve_powerflow_target_id(target_id)

    try:
        if hasattr(db, 'ModelClasses') and hasattr(db.ModelClasses, 'VariableConfig'):
            model = db.ModelClasses.VariableConfig
            query = model.query

            if hasattr(model, 'target_id'):
                if scoped_target_id is None:
                    config = (
                        query.filter(model.target_id.is_(None))
                        .order_by(model.id.desc())
                        .first()
                    )
                else:
                    config = (
                        query.filter(model.target_id == int(scoped_target_id))
                        .order_by(model.id.desc())
                        .first()
                    )
                    if not config:
                        logger.debug(
                            "No scoped VariableConfig row for target_id=%s; using built-in defaults",
                            scoped_target_id,
                        )
            else:
                config = query.order_by(model.id.desc()).first()

            if config:
                currency = config.currency or currency
                # Zero is a valid price and a valid emission factor.
                if config.price_per_kwh is not None:
                    price_per_kwh = float(config.price_per_kwh)
                if config.co2_factor is not None:
                    co2_factor = float(config.co2_factor)
    except Exception as exc:
        logger.debug(f"Could not read PowerFlow settings for Multi-NUT summary: {exc}")

    return currency, price_per_kwh, co2_factor



def _target_timezone(target_id: int):
    # Local import avoids a circular dependency with the domain adapters.
    from .domain_proxy import _resolve_target_timezone

    return _resolve_target_timezone(target_id, pytz.UTC)


def _metric_series(history: List[Dict[str, object]], metric: str) -> List[Dict[str, object]]:
    points = []
    for row in history:
        value = to_float(extract_metric(row, metric))
        if value is not None:
            points.append({'x': row['_ts_ms'], 'y': round(value, 2)})
    return points


def _status_events(rows: List[Dict[str, object]]) -> Tuple[List[Dict[str, object]], str]:
    """Return the status changes and the latest status as reported."""
    events: List[Dict[str, object]] = []
    latest_status = 'UNKNOWN'
    for row in rows:
        latest_status = str(extract_metric(row, 'ups_status') or latest_status)
        normalized = latest_status.strip().upper()
        if normalized and (not events or events[-1]['status'] != normalized):
            events.append({'x': row['_ts_ms'], 'status': normalized})
    return events, latest_status


def _with_timestamps(rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    stamped = []
    for row in rows:
        timestamp = parse_iso_timestamp(row.get('timestamp_utc'))
        if timestamp:
            stamped.append({**row, '_ts': timestamp, '_ts_ms': int(timestamp.timestamp() * 1000)})
    return stamped


def _power_watts(row: Dict[str, object], target_id: int) -> float:
    power = to_float(extract_metric(row, 'ups_realpower'))
    if power is None:
        power = compute_realpower_watts(row, target_id=target_id, nominal_default=0.0)
    return power


def _snapshot_intervals(history: List[Dict[str, object]], target_id: int):
    """Yield start, hours and power of the time between consecutive snapshots."""
    for previous, current in zip(history, history[1:]):
        delta_hours = (current['_ts'] - previous['_ts']).total_seconds() / 3600
        if delta_hours > 0:
            # Prevent huge gaps from inflating estimates.
            yield previous['_ts'], min(delta_hours, 1 / 3), _power_watts(previous, target_id)


def _hourly_intervals(history: List[Dict[str, object]], target_id: int):
    """Yield start, measured hours and average power of every stored hour."""
    for row in history:
        if row['measured_count']:
            # Snapshots are stored once a minute.
            yield row['_ts'], min(1.0, row['measured_count'] / 60), _power_watts(row, target_id)


def build_target_dashboard(target_id: int, hours: int = 24) -> Dict[str, object]:
    """Build summary and chart series for target dashboard."""
    hourly = hours > _SNAPSHOT_HOURS
    if hourly:
        history = _with_timestamps(load_hourly_history(target_id, hours))
        status_rows = _with_timestamps(load_status_changes(target_id, hours))
        samples = sum(row['sample_count'] for row in history)
        intervals = _hourly_intervals(history, target_id)
    else:
        history = _with_timestamps(load_target_history(target_id, hours=hours, limit=20000))
        status_rows = history
        samples = len(history)
        intervals = _snapshot_intervals(history, target_id)

    currency, price_per_kwh, co2_factor = get_powerflow_settings(target_id=target_id)
    tariff = load_tariff(target_id, price_per_kwh)
    timezone = _target_timezone(target_id) if tariff.active else pytz.UTC

    energy_wh = 0.0
    period_cost = 0.0
    for start, duration, power in intervals:
        energy_part = compute_energy_wh(power, duration, target_id=target_id)
        energy_wh += energy_part
        if tariff.active:
            local_start = start.astimezone(timezone)
            if hourly:
                price = tariff.average_price(local_start, local_start + timedelta(hours=1))
            else:
                price = tariff.price_at(local_start)
            period_cost += compute_cost(energy_part, price, target_id=target_id)
    if not tariff.active:
        period_cost = compute_cost(energy_wh, price_per_kwh, target_id=target_id)

    weighted_load = load_weight = 0.0
    for row in history:
        load = to_float(extract_metric(row, 'ups_load'))
        if load is not None:
            weight = row['measured_count'] if hourly else 1
            weighted_load += load * weight
            load_weight += weight

    status_events, latest_status = _status_events(status_rows)
    return {
        'summary': {
            'energy_wh': round(energy_wh, 2),
            'cost': round(period_cost, 4),
            'currency': currency,
            'co2_kg': round(compute_co2_kg(energy_wh, co2_factor, target_id=target_id), 4),
            'avg_load': round(weighted_load / load_weight, 2) if load_weight else 0.0,
            'latest_status': latest_status,
            'samples': samples,
            'events_count': len(status_events),
        },
        'series': {
            'power': [{'x': row['_ts_ms'], 'y': round(_power_watts(row, target_id), 2)} for row in history],
            'battery': _metric_series(history, 'battery_charge'),
            'load': _metric_series(history, 'ups_load'),
            'voltage': _metric_series(history, 'input_voltage'),
            'status_events': status_events,
        },
    }


def list_targets_overview(hours: int = 24) -> List[Dict[str, object]]:
    """Build compact overview payload for all enabled targets."""
    targets = list_targets(include_disabled=False)
    overview = []

    for target in targets:
        dashboard = build_target_dashboard(target['id'], hours=hours)
        latest = get_latest_target_snapshot(target['id'])
        channels = _build_target_channels(target['id'])
        runtime_status = _target_runtime_status(
            target=target,
            latest=latest,
            fallback=dashboard['summary'].get('latest_status', 'UNKNOWN'),
        )
        is_runtime_offline = target.get('last_test_status') is False
        summary = dict(dashboard['summary'])
        summary['latest_status'] = runtime_status
        if is_runtime_offline:
            summary['avg_load'] = 0.0

        overview.append({
            'target': target,
            'latest': latest,
            'summary': summary,
            'channels': channels,
            'latest_metrics': {
                'ups_status': runtime_status,
                'battery_charge': None if is_runtime_offline else to_float(_extract_latest_metric(latest, 'battery_charge')),
                'battery_runtime': None if is_runtime_offline else to_float(_extract_latest_metric(latest, 'battery_runtime')),
                'ups_realpower': None if is_runtime_offline else to_float(_extract_latest_metric(latest, 'ups_realpower')),
                'ups_load': None if is_runtime_offline else to_float(_extract_latest_metric(latest, 'ups_load')),
                'input_voltage': None if is_runtime_offline else to_float(_extract_latest_metric(latest, 'input_voltage')),
            },
        })

    return overview


def build_multi_target_report(hours: int = 24, target_id: Optional[int] = None) -> Dict[str, object]:
    """Build a JSON-friendly report for one target or all enabled targets."""
    bounded_hours = max(1, min(int(hours or 24), 24 * 365))
    overview = list_targets_overview(hours=bounded_hours)
    generated_at = datetime.now(pytz.UTC).isoformat()

    if target_id is not None:
        selected = next((item for item in overview if item['target']['id'] == int(target_id)), None)
        if not selected:
            raise ValueError('Target not found')

        target_dashboard = build_target_dashboard(selected['target']['id'], hours=bounded_hours)
        return {
            'scope': 'selected',
            'generated_at': generated_at,
            'hours': bounded_hours,
            'target': selected['target'],
            'latest': selected['latest'],
            'summary': target_dashboard['summary'],
            'series': target_dashboard['series'],
        }

    totals = {
        'energy_wh': 0.0,
        'cost': 0.0,
        'co2_kg': 0.0,
        'samples': 0,
        'events_count': 0,
    }
    load_values: List[float] = []
    currency = 'EUR'

    for item in overview:
        summary = item['summary']
        totals['energy_wh'] += float(summary.get('energy_wh', 0.0) or 0.0)
        totals['cost'] += float(summary.get('cost', 0.0) or 0.0)
        totals['co2_kg'] += float(summary.get('co2_kg', 0.0) or 0.0)
        totals['samples'] += int(summary.get('samples', 0) or 0)
        totals['events_count'] += int(summary.get('events_count', 0) or 0)
        currency = summary.get('currency') or currency

        avg_load = to_float(summary.get('avg_load'))
        if avg_load is not None:
            load_values.append(avg_load)

    return {
        'scope': 'all',
        'generated_at': generated_at,
        'hours': bounded_hours,
        'targets': overview,
        'summary': {
            'energy_wh': round(totals['energy_wh'], 2),
            'cost': round(totals['cost'], 4),
            'currency': currency,
            'co2_kg': round(totals['co2_kg'], 4),
            'avg_load': round(sum(load_values) / len(load_values), 2) if load_values else 0.0,
            'samples': totals['samples'],
            'events_count': totals['events_count'],
            'target_count': len(overview),
        },
    }
