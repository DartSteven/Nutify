"""Snapshot persistence helpers for Multi-NUT."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import pytz

from core.db.ups import db
from core.logger import system_logger as logger

from .storage_core import (
    coerce_int,
    get_target_with_policy,
    models,
    utc_now,
)
from .rollups import ensure_rollup_storage_support, update_rollups_after_snapshot
from core.numbers_util import to_float


CANONICAL_FLOAT_FIELDS = (
    'ups_load',
    'ups_power',
    'ups_power_nominal',
    'ups_realpower',
    'ups_realpower_nominal',
    'battery_charge',
    'battery_charge_low',
    'battery_charge_warning',
    'battery_runtime',
    'battery_runtime_low',
    'battery_voltage',
    'battery_voltage_nominal',
    'battery_current',
    'battery_temperature',
    'battery_alarm_threshold',
    'input_voltage',
    'input_voltage_nominal',
    'input_transfer_low',
    'input_transfer_high',
    'input_current',
    'input_frequency',
    'input_frequency_nominal',
    'output_voltage',
    'output_voltage_nominal',
    'output_current',
    'output_frequency',
    'output_frequency_nominal',
)

CANONICAL_TEXT_FIELDS = (
    'ups_status',
    'input_sensitivity',
    'device_model',
    'device_serial',
    'device_mfr',
    'battery_type',
    'battery_date',
    'battery_mfr_date',
)

PROFILE_TEXT_FIELDS = (
    'input_sensitivity',
    'device_model',
    'device_serial',
    'device_mfr',
    'battery_type',
    'battery_date',
    'battery_mfr_date',
)

_PROFILE_CACHE: Dict[int, tuple[float, Dict[str, object]]] = {}
_PROFILE_CACHE_TTL = 30.0


def _safe_text(value):
    if value is None:
        return None
    return str(value)


def _serialize_json(payload: Dict[str, object]) -> str:
    try:
        return json.dumps(payload or {}, ensure_ascii=True)
    except Exception:
        return '{}'


def _model_space():
    return getattr(db, 'ModelClasses', None)


def _profile_model():
    model_space = _model_space()
    if model_space is None:
        return None
    return getattr(model_space, 'UPSMonitorTargetProfile', None)


def _load_profile_payload(target_id: int) -> Dict[str, object]:
    cache_key = int(target_id)
    now_monotonic = time.monotonic()
    cached = _PROFILE_CACHE.get(cache_key)
    if cached and cached[0] > now_monotonic:
        return dict(cached[1])

    Profile = _profile_model()
    if Profile is None:
        return {}

    row = Profile.query.filter(Profile.target_id == cache_key).first()
    if row is None:
        payload: Dict[str, object] = {}
    else:
        payload = row.to_dict() if hasattr(row, 'to_dict') else {
            field_name: getattr(row, field_name, None) for field_name in PROFILE_TEXT_FIELDS
        }

    _PROFILE_CACHE[cache_key] = (now_monotonic + _PROFILE_CACHE_TTL, dict(payload))
    return payload


def _persist_profile_fields(target_id: int, metrics: Dict[str, object]):
    Profile = _profile_model()
    if Profile is None:
        return

    row = Profile.query.filter(Profile.target_id == int(target_id)).first()
    if row is None:
        row = Profile(target_id=int(target_id))
        db.session.add(row)

    changed = False
    for field_name in PROFILE_TEXT_FIELDS:
        value = _safe_text(metrics.get(field_name))
        if value is None:
            continue
        if getattr(row, field_name, None) != value:
            setattr(row, field_name, value)
            changed = True

    if changed:
        _PROFILE_CACHE[int(target_id)] = (
            time.monotonic() + _PROFILE_CACHE_TTL,
            row.to_dict() if hasattr(row, 'to_dict') else {
                field_name: getattr(row, field_name, None) for field_name in PROFILE_TEXT_FIELDS
            },
        )


def _latest_non_null_payload(target_id: int, payload_field: str) -> Optional[str]:
    _, _, Data = models()
    if not hasattr(Data, payload_field):
        return None
    column = getattr(Data, payload_field)
    row = db.session.query(column).filter(
        Data.target_id == int(target_id),
        column.isnot(None),
    ).order_by(
        Data.timestamp_utc.desc()
    ).first()
    if not row:
        return None
    return row[0]


def _shard_key_for(timestamp_utc: datetime, strategy: str, granularity: str) -> Optional[str]:
    if strategy == 'shared':
        return 'shared'
    if strategy != 'sharded':
        return None
    if granularity == 'day':
        return timestamp_utc.strftime('%Y%m%d')
    return timestamp_utc.strftime('%Y%m')


def _snapshot_row_kwargs(
    metrics: Dict[str, object],
    timestamp_utc: datetime,
    strategy: str,
    granularity: str,
    raw_payload: Optional[Dict[str, object]] = None,
    previous_data_json: Optional[str] = None,
    previous_raw_json: Optional[str] = None,
) -> Dict[str, object]:
    canonical_metrics = dict(metrics or {})
    for field_name in PROFILE_TEXT_FIELDS:
        canonical_metrics.pop(field_name, None)

    canonical_json = _serialize_json(canonical_metrics)
    source_raw_json = _serialize_json(raw_payload or {})

    kwargs = {
        'timestamp_utc': timestamp_utc,
        'shard_key': _shard_key_for(timestamp_utc, strategy, granularity),
        'data_json': None if canonical_json == previous_data_json else canonical_json,
        'raw_json': None if source_raw_json == previous_raw_json else source_raw_json,
    }

    for field_name in CANONICAL_FLOAT_FIELDS:
        kwargs[field_name] = to_float(metrics.get(field_name))
    for field_name in CANONICAL_TEXT_FIELDS:
        if field_name in PROFILE_TEXT_FIELDS:
            kwargs[field_name] = None
            continue
        kwargs[field_name] = _safe_text(metrics.get(field_name))

    return kwargs


def should_poll_target(policy, now_utc: datetime, last_polled_at: Optional[datetime] = None) -> bool:
    """Decide if target should be polled on this cycle."""
    last_polled_at = last_polled_at or (policy.last_polled_at if policy else None)
    if not policy or not last_polled_at:
        return True

    if isinstance(last_polled_at, datetime) and last_polled_at.tzinfo is None:
        last_polled_at = pytz.UTC.localize(last_polled_at)

    interval = coerce_int(policy.polling_interval, 5, 1, 60)
    return now_utc >= (last_polled_at + timedelta(seconds=interval))


def _save_snapshot_main_db(
    target_id: int,
    policy,
    metrics: Dict[str, object],
    timestamp_utc: datetime,
    raw_payload: Optional[Dict[str, object]] = None,
):
    ensure_rollup_storage_support()
    _, _, Data = models()
    _persist_profile_fields(target_id, metrics)

    previous_data_json = _latest_non_null_payload(target_id, 'data_json')
    previous_raw_json = _latest_non_null_payload(target_id, 'raw_json')

    row_kwargs = _snapshot_row_kwargs(
        metrics=metrics,
        timestamp_utc=timestamp_utc,
        strategy=policy.db_strategy,
        granularity=policy.shard_granularity,
        raw_payload=raw_payload,
        previous_data_json=previous_data_json,
        previous_raw_json=previous_raw_json,
    )
    row_kwargs['target_id'] = target_id
    record = Data(**row_kwargs)
    db.session.add(record)


def infer_error_status(error_message: str | None) -> str:
    """Map poll error message to a canonical offline status."""
    message = str(error_message or '').strip().lower()
    if not message:
        return 'ERROR'

    if 'timed out' in message or 'timeout' in message:
        return 'TIMEOUT'

    connection_markers = (
        'connection refused',
        'connection reset',
        'network is unreachable',
        'no route to host',
        'name or service not known',
        'unknown host',
        'not connected',
        'no such file',
        'driver not connected',
        'cannot open',
        'ups is unavailable',
        'data stale',
        'not responding',
    )
    if any(marker in message for marker in connection_markers):
        return 'NOCOMM'

    return 'ERROR'


def _prune_main_db_data(target_id: int, retention_days: int):
    if retention_days <= 0:
        return
    _, _, Data = models()
    cutoff = utc_now() - timedelta(days=retention_days)
    Data.query.filter(
        Data.target_id == target_id,
        Data.timestamp_utc < cutoff,
    ).delete(synchronize_session=False)
    # Hours and longer periods stay: they are small and keep the long charts.
    Rollup = _model_space().UPSMonitorRollup
    Rollup.query.filter(
        Rollup.target_id == target_id,
        Rollup.granularity == 'minute',
        Rollup.bucket_start_utc < cutoff,
    ).delete(synchronize_session=False)


def record_target_snapshot(
    target,
    policy,
    metrics: Dict[str, object],
    timestamp_utc: Optional[datetime] = None,
    raw_payload: Optional[Dict[str, object]] = None,
):
    """Persist one target snapshot based on selected db strategy."""
    timestamp_utc = timestamp_utc or utc_now()
    _save_snapshot_main_db(
        target_id=target.id,
        policy=policy,
        metrics=metrics,
        timestamp_utc=timestamp_utc,
        raw_payload=raw_payload,
    )
    try:
        update_rollups_after_snapshot(
            target_id=target.id,
            timestamp_utc=timestamp_utc,
            metrics=metrics,
        )
    except Exception as rollup_exc:
        logger.debug(f"Rollup update skipped for target {target.id}: {rollup_exc}")
    _prune_main_db_data(target.id, coerce_int(policy.retention_days, 0, 0, 3650))

    policy.last_polled_at = timestamp_utc
    policy.last_success_at = timestamp_utc
    policy.last_error = None
    db.session.commit()


def mark_poll_error(target_id: int, error_message: str, timestamp_utc: Optional[datetime] = None):
    """Persist error status for target policy."""
    _, Policy, _ = models()
    policy = Policy.query.filter_by(target_id=target_id).first()
    if not policy:
        return

    timestamp_utc = timestamp_utc or utc_now()
    policy.last_polled_at = timestamp_utc
    policy.last_error = str(error_message)[:1000]
    db.session.commit()


def record_target_error_snapshot(
    target,
    policy,
    error_message: str,
    timestamp_utc: Optional[datetime] = None,
) -> str:
    """
    Persist an offline snapshot for a failed target poll and mark policy error state.

    Returns the canonical offline status assigned to the snapshot.
    """
    timestamp_utc = timestamp_utc or utc_now()
    normalized_error = str(error_message or '').strip()
    offline_status = infer_error_status(normalized_error)
    metrics = {'ups_status': offline_status}
    raw_payload = {'poll_error': normalized_error, 'offline_status': offline_status}
    _save_snapshot_main_db(
        target_id=target.id,
        policy=policy,
        metrics=metrics,
        timestamp_utc=timestamp_utc,
        raw_payload=raw_payload,
    )
    try:
        update_rollups_after_snapshot(
            target_id=target.id,
            timestamp_utc=timestamp_utc,
            metrics=metrics,
        )
    except Exception as rollup_exc:
        logger.debug(f"Rollup update skipped for error snapshot target {target.id}: {rollup_exc}")
    _prune_main_db_data(target.id, coerce_int(policy.retention_days, 0, 0, 3650))

    policy.last_polled_at = timestamp_utc
    policy.last_error = normalized_error[:1000]
    db.session.commit()
    return offline_status


def _load_snapshots_main_db(target_id: int, hours: int, limit: int):
    _, _, Data = models()
    cutoff = utc_now() - timedelta(hours=hours)
    rows = Data.query.filter(
        Data.target_id == target_id,
        Data.timestamp_utc >= cutoff,
    ).order_by(Data.timestamp_utc.desc()).limit(limit).all()

    return [row.to_dict() for row in reversed(rows)]


def _latest_snapshot_main_db(target_id: int) -> Optional[Dict[str, object]]:
    _, _, Data = models()
    row = Data.query.filter(
        Data.target_id == target_id,
    ).order_by(Data.timestamp_utc.desc()).first()

    return row.to_dict() if row else None


def load_target_history(target_id: int, hours: int = 24, limit: int = 5000) -> List[Dict[str, object]]:
    """Load target history from the shared storage backend."""
    target, policy = get_target_with_policy(target_id)
    if not target or not policy:
        return []

    bounded_hours = coerce_int(hours, 24, 1, 24 * 365)
    bounded_limit = coerce_int(limit, 5000, 10, 20000)
    return _load_snapshots_main_db(target.id, bounded_hours, bounded_limit)


def get_latest_target_snapshot(target_id: int) -> Optional[Dict[str, object]]:
    """Return latest snapshot for target."""
    target, policy = get_target_with_policy(target_id)
    if not target or not policy:
        return None

    return _latest_snapshot_main_db(target.id)


def extract_metric(row: Dict[str, object], key: str):
    """Extract metric from row or JSON payload fallback."""
    value = row.get(key)
    if value is not None:
        return value

    raw_json = row.get('data_json')
    if raw_json:
        try:
            payload = json.loads(raw_json)
            if isinstance(payload, dict):
                if key in payload:
                    return payload.get(key)
                dot_variant = key.replace('_', '.')
                if dot_variant in payload:
                    return payload.get(dot_variant)
        except Exception:
            pass

    original_raw = row.get('raw_json')
    if original_raw:
        try:
            payload = json.loads(original_raw)
            if isinstance(payload, dict):
                if key in payload:
                    return payload.get(key)
                dot_variant = key.replace('_', '.')
                if dot_variant in payload:
                    return payload.get(dot_variant)
        except Exception:
            pass

    if key in PROFILE_TEXT_FIELDS:
        target_id = row.get('target_id')
        if target_id is not None:
            profile_payload = _load_profile_payload(int(target_id))
            if key in profile_payload and profile_payload.get(key) is not None:
                return profile_payload.get(key)

    return None


def parse_iso_timestamp(value: str) -> Optional[datetime]:
    """Parse iso timestamp to UTC datetime."""
    if not value:
        return None

    normalized_value = str(value).strip()
    if normalized_value.endswith('Z'):
        normalized_value = f"{normalized_value[:-1]}+00:00"

    try:
        parsed = datetime.fromisoformat(normalized_value)
    except (TypeError, ValueError):
        return None

    if parsed.tzinfo is None:
        return pytz.UTC.localize(parsed)
    return parsed.astimezone(pytz.UTC)
