"""History of every electrical and environmental value the UPS reports."""

from __future__ import annotations

import json
from typing import Dict, List, Optional

import pytz
from sqlalchemy import func

from core.db.ups import db
from core.multi_nut.domain_proxy import (
    _downsample_extrema,
    _normalize_period_window,
    _resolve_target_timezone,
    _select_history_rollup_granularity,
)
from core.multi_nut.rollups import ROLLUP_FLOAT_FIELDS, load_rollup_history
from core.multi_nut.storage_core import models

from .measurements import discover_measurements, to_number
from .variables import latest_variables


_MAX_ROWS = 2000
_MAX_POINTS = 600


def _sampled_rows(Data, target_id: int, start_utc, end_utc, columns, required=None):
    """Read at most a few thousand evenly spaced rows of the window."""
    window = (
        Data.target_id == int(target_id),
        Data.timestamp_utc >= start_utc,
        Data.timestamp_utc < end_utc,
    )
    query = db.session.query(Data.timestamp_utc, *columns).filter(*window)
    if required is not None:
        query = query.filter(required.isnot(None))
    total = query.count()
    if total > _MAX_ROWS:
        step = total // _MAX_ROWS + 1
        position = func.row_number().over(order_by=Data.timestamp_utc).label('position')
        numbered = query.add_columns(position).subquery()
        names = [column.key for column in (Data.timestamp_utc, *columns)]
        query = db.session.query(*(numbered.c[name] for name in names)).filter(numbered.c.position % step == 0)
        return query.order_by(numbered.c.timestamp_utc.asc()).all()
    return query.order_by(Data.timestamp_utc.asc()).all()


def _timestamp_ms(value) -> int:
    value = pytz.UTC.localize(value) if value.tzinfo is None else value
    return int(value.timestamp() * 1000)


def _summary(points: List[Dict[str, float]]) -> Dict[str, Optional[float]]:
    values = [point['value'] for point in points]
    if not values:
        return {'min': None, 'max': None, 'avg': None}
    return {'min': min(values), 'max': max(values), 'avg': sum(values) / len(values)}


def _column_summary(Data, target_id: int, start_utc, end_utc, column) -> Dict[str, Optional[float]]:
    """Exact extremes, which evenly spaced samples could miss."""
    low, high, mean = db.session.query(func.min(column), func.max(column), func.avg(column)).filter(
        Data.target_id == int(target_id),
        Data.timestamp_utc >= start_utc,
        Data.timestamp_utc < end_utc,
    ).one()
    return {'min': low, 'max': high, 'avg': mean}


def build_trends(target_id: int, groups, fallback_tz, **period_args) -> List[Dict[str, object]]:
    """Return current value, extremes and history for each reported measurement."""
    variables, _ = latest_variables(target_id)
    metrics = discover_measurements(variables, groups)
    if not metrics:
        return []

    tz = _resolve_target_timezone(target_id, fallback_tz)
    start_local, end_local = _normalize_period_window(tz=tz, **period_args)
    start_utc, end_utc = start_local.astimezone(pytz.UTC), end_local.astimezone(pytz.UTC)
    granularity = _select_history_rollup_granularity(period_args.get('period', 'day'), start_local, end_local)
    _, _, Data = models()

    series: Dict[str, List[Dict[str, float]]] = {metric['key']: [] for metric in metrics}
    column_of = {metric['key']: metric['key'].replace('.', '_') for metric in metrics}
    rollup_keys = {key for key, column in column_of.items() if granularity and column in ROLLUP_FLOAT_FIELDS}
    if rollup_keys:
        rows = load_rollup_history(
            target_id,
            granularity=granularity,
            start_utc=start_utc,
            end_utc=end_utc,
            metric_names=[column_of[key] for key in rollup_keys],
        )
        for row in rows:
            for key in rollup_keys:
                value = to_number(row.get(column_of[key]))
                if value is not None:
                    series[key].append({'timestamp': row['_timestamp_ms'], 'value': value})

    column_keys = [key for key in series if key not in rollup_keys and hasattr(Data, column_of[key])]
    if column_keys:
        columns = [getattr(Data, column_of[key]) for key in column_keys]
        for row in _sampled_rows(Data, target_id, start_utc, end_utc, columns):
            for key, value in zip(column_keys, row[1:]):
                number = to_number(value)
                if number is not None:
                    series[key].append({'timestamp': _timestamp_ms(row[0]), 'value': number})

    json_keys = [key for key in series if key not in rollup_keys and key not in column_keys]
    if json_keys:
        # Payloads are stored only when they differ from the previous one.
        rows = _sampled_rows(Data, target_id, start_utc, end_utc, [Data.raw_json], required=Data.raw_json)
        for timestamp, raw in rows:
            try:
                payload = json.loads(raw)
            except (TypeError, ValueError):
                continue
            for key in json_keys:
                number = to_number(payload.get(key))
                if number is not None:
                    series[key].append({'timestamp': _timestamp_ms(timestamp), 'value': number})

    for metric in metrics:
        key = metric['key']
        metric.update(
            _column_summary(Data, target_id, start_utc, end_utc, getattr(Data, column_of[key]))
            if hasattr(Data, column_of[key]) else _summary(series[key])
        )
        metric['series'] = _downsample_extrema(series[key], max_points=_MAX_POINTS)
    return metrics
