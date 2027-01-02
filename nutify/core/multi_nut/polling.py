"""Polling helpers for Multi-NUT targets."""

from __future__ import annotations
from datetime import datetime
from typing import Dict, List, Optional
from core.db.ups import db
from core.db.ups.cache import websocket
from core.logger import system_logger as logger
from flask import current_app
from . import event_queue
from .connection import normalize_metrics
from .live_variables import mark_unreachable, remember_variables
from .minute_buffer import MinuteBuffer
from .notifications import dispatch_target_event_notifications
from .poll_writes import PollWrites
from .power_events import collect_poll_failure_events, collect_poll_success_events, collect_power_transition_events
from .status_events import collect_status_events
from .storage import (
    coerce_int,
    enabled_targets_count,
    get_enabled_targets,
    get_monitoring_profile,
    get_target_with_policy,
    has_multiple_enabled_targets,
    infer_error_status,
    mark_poll_error,
    record_target_error_snapshot,
    record_target_snapshot,
    should_poll_target,
    utc_now,
)
from .target_reader import TargetReader

_minute_buffer = MinuteBuffer()
_reader = TargetReader()
_writes = PollWrites()


def _flush_completed_minute_if_due(target, policy, now_utc: datetime):
    """Persist one aggregated row when minute rollover occurs for the target."""
    pending = _minute_buffer.pop_completed_minute(target.id, now_utc)
    if not pending:
        return

    minute_bucket, metrics, raw_payload = pending
    flush_timestamp = minute_bucket.replace(second=59, microsecond=999999)

    record_target_snapshot(
        target=target,
        policy=policy,
        metrics=metrics,
        timestamp_utc=flush_timestamp,
        raw_payload=raw_payload,
    )


def _mark_poll_success(policy, timestamp_utc: datetime):
    """Persist polling metadata without creating a data snapshot row."""
    policy.last_polled_at = timestamp_utc
    policy.last_success_at = timestamp_utc
    policy.last_error = None


def _emit_target_update(target_id: int, target_name: str, metrics: Dict[str, object], timestamp_iso: str):
    """Send websocket update for multi-target pages."""
    if websocket is None or not hasattr(websocket, 'emit'):
        logger.debug('Skipping Multi-NUT websocket emit: websocket transport is not available')
        return

    normalized_metrics: Dict[str, object] = {}
    for key, value in (metrics or {}).items():
        if key in {'target_id', 'target_name'}:
            continue
        normalized_metrics[str(key)] = value

    payload = {
        'target_id': target_id,
        'target_name': target_name,
        'timestamp': timestamp_iso,
        'metrics': normalized_metrics,
    }
    websocket.emit('multi_target_update', payload)


def _offline_metrics(status: str) -> Dict[str, object]:
    """Build minimal metric payload for offline websocket updates."""
    return {'ups_status': status, 'battery_charge': None, 'battery_runtime': None, 'ups_load': None, 'ups_realpower': None, 'input_voltage': None}


def _emit_lifecycle_event(*, target, event_type: str, metrics: Optional[Dict[str, object]] = None, reason: Optional[object] = None) -> None:
    """Queue a target event for the canonical UPS event pipeline."""
    target_id = int(target.id)
    event = str(event_type).upper()
    payload_metrics = dict(metrics or {})
    payload = {
        'ups': target.ups_name,
        'event': event,
        'target_id': target_id,
        'source_ip': target.host,
        'target_name': target.name,
    }
    if reason is not None:
        payload['message'] = str(reason)
    payload.update(payload_metrics)

    def deliver():
        from core.upsmon import handle_nut_event

        if handle_nut_event(current_app, payload):
            return
        logger.warning("Event handler failed; sending only the notifications target_id=%s event=%s", target_id, event)
        db.session.rollback()
        current_target, current_policy = get_target_with_policy(target_id)
        if current_target is None:
            return
        result = dispatch_target_event_notifications(
            target=current_target,
            policy=current_policy,
            event_type=event,
            metrics=payload_metrics,
            reason=str(reason or ''),
        )
        logger.info("Notifications for target_id=%s event=%s success=%s", target_id, event, result.get('success'))

    event_queue.submit(current_app._get_current_object(), target_id, deliver)


def _persist_error_state(
    target,
    policy,
    error_message: str,
    timestamp_utc: datetime,
    confirmed_outage: bool,
    target_context: str,
) -> str:
    """Persist diagnostics immediately and an offline snapshot after debounce."""
    offline_status = infer_error_status(error_message) if confirmed_outage else 'ERROR'
    result = (confirmed_outage, error_message)
    if not _writes.is_due(target.id, result, timestamp_utc):
        return offline_status
    if confirmed_outage:
        try:
            offline_status = record_target_error_snapshot(
                target=target,
                policy=policy,
                error_message=error_message,
                timestamp_utc=timestamp_utc,
            )
        except Exception as snapshot_exc:
            db.session.rollback()
            mark_poll_error(target.id, error_message, timestamp_utc=timestamp_utc)
            logger.error(
                f"Multi-NUT failed to persist error snapshot for {target_context}: {snapshot_exc}"
            )
    else:
        mark_poll_error(target.id, error_message, timestamp_utc=timestamp_utc)

    target.last_test_status = False
    target.last_test_error = str(error_message)[:1000]
    db.session.commit()
    _writes.mark_stored(target.id, result, timestamp_utc)
    return offline_status


def get_multi_polling_sleep_seconds(default_interval: int = 1) -> int:
    """
    Return the scheduler cadence for the multi-target polling loop.

    The global loop has to wake up at least as fast as the smallest target
    interval so each target policy can be respected by should_poll_target().
    """
    try:
        intervals: List[int] = []
        for _target, policy in get_enabled_targets():
            if not policy:
                continue
            interval = coerce_int(getattr(policy, 'polling_interval', default_interval), 5, 1, 60)
            intervals.append(interval)

        if not intervals:
            return max(1, int(default_interval))
        return max(1, min(intervals))
    except Exception as exc:
        logger.debug(f"Unable to compute Multi-NUT loop interval: {exc}")
        return max(1, int(default_interval))


def poll_multi_targets_once(timeout: int = 10) -> Dict[str, object]:
    """Ask every target that is due and process the answers that arrived."""
    now_utc = utc_now()
    polled = 0
    skipped = 0
    failed = 0
    events: List[Dict[str, object]] = []

    targets = {target.id: (target, policy) for target, policy in get_enabled_targets()}
    for target, policy in targets.values():
        if _reader.is_pending(target.id) or not should_poll_target(
            policy, now_utc, _writes.last_polled_at(target.id)):
            skipped += 1
            continue
        try:
            _flush_completed_minute_if_due(target=target, policy=policy, now_utc=now_utc)
        except Exception as flush_exc:
            db.session.rollback()
            logger.error(f"Multi-NUT minute flush failed for target_id={target.id}: {flush_exc}")
        _writes.mark_polled(target.id, now_utc)
        policy_interval = coerce_int(getattr(policy, 'polling_interval', 5), 5, 1, 60)
        _reader.request(
            current_app._get_current_object(),
            target,
            timeout=max(2, min(int(timeout), policy_interval + 1)),
            requested_at=now_utc,
        )

    for target_id, reading in _reader.collect():
        if target_id not in targets:
            continue
        target, policy = targets[target_id]
        success, raw_payload, error = reading.success, reading.payload, reading.error
        now_utc = reading.requested_at
        target_context = (
            f"id={target.id} name={target.name} "
            f"target={target.ups_name}@{target.host}:{target.port}"
        )

        if not success:
            failed += 1
            outage_events = collect_poll_failure_events(target.id)
            if 'COMMBAD' in outage_events:
                mark_unreachable(target.id)
            offline_status = _persist_error_state(
                target=target,
                policy=policy,
                error_message=str(error),
                timestamp_utc=now_utc,
                confirmed_outage='COMMBAD' in outage_events,
                target_context=target_context,
            )

            logger.warning(f"Multi-NUT polling failed for {target_context}: {error}")

            _emit_target_update(
                target_id=target.id,
                target_name=target.name,
                metrics=_offline_metrics(offline_status),
                timestamp_iso=now_utc.isoformat(),
            )

            for outage_event in outage_events:
                _emit_lifecycle_event(
                    target=target,
                    event_type=outage_event,
                    metrics={},
                    reason=error,
                )

            events.append(
                {
                    'target_id': target.id,
                    'target_name': target.name,
                    'status': 'error',
                    'ups_status': offline_status,
                    'error': error,
                }
            )
            continue

        metrics = normalize_metrics(raw_payload, target_id=target.id)
        remember_variables(target.id, raw_payload)

        try:
            _minute_buffer.add_sample(
                target_id=target.id,
                timestamp_utc=now_utc,
                metrics=metrics,
                raw_payload=raw_payload,
            )
            if _writes.is_due(target.id, 'success', now_utc):
                _mark_poll_success(policy, now_utc)
                target.last_test_status = True
                target.last_test_error = None
                db.session.commit()
                _writes.mark_stored(target.id, 'success', now_utc)

            _emit_target_update(
                target_id=target.id,
                target_name=target.name,
                metrics=metrics,
                timestamp_iso=now_utc.isoformat(),
            )

            logger.debug(f"Multi-NUT polling success for {target_context}")

            for recovery_event in collect_poll_success_events(target.id):
                _emit_lifecycle_event(
                    target=target,
                    event_type=recovery_event,
                    metrics=metrics,
                )
            state_events = collect_power_transition_events(target.id, metrics) + collect_status_events(target.id, metrics)
            for power_event in state_events:
                _emit_lifecycle_event(
                    target=target,
                    event_type=power_event,
                    metrics=metrics,
                )

            try:
                from core.scripts.script_actions import maybe_execute_script_actions

                maybe_execute_script_actions(
                    active_db=db,
                    event_type='',
                    metrics=metrics,
                    payload={'target_id': target.id},
                    target_id=target.id,
                )
            except Exception as script_exc:
                logger.error(
                    "Script action poll evaluation failed for target_id=%s: %s",
                    target.id,
                    script_exc,
                    exc_info=True,
                )

            polled += 1
            events.append(
                {
                    'target_id': target.id,
                    'target_name': target.name,
                    'status': 'ok',
                }
            )
        except Exception as exc:
            failed += 1
            db.session.rollback()
            mark_poll_error(
                target.id,
                f"Snapshot persistence failed: {exc}",
                timestamp_utc=now_utc,
            )
            target.last_test_status = True
            target.last_test_error = None
            db.session.commit()
            _emit_target_update(
                target_id=target.id,
                target_name=target.name,
                metrics=metrics,
                timestamp_iso=now_utc.isoformat(),
            )
            logger.error(f"Multi-NUT snapshot buffering failed for {target_context}: {exc}")
            events.append(
                {
                    'target_id': target.id,
                    'target_name': target.name,
                    'status': 'error',
                    'ups_status': metrics.get('ups_status'),
                    'error': str(exc),
                }
            )

    if polled > 0 or failed > 0:
        logger.info(
            f"Multi-NUT polling cycle complete: polled={polled}, failed={failed}, skipped={skipped}"
        )

    return {
        'polled': polled,
        'failed': failed,
        'skipped': skipped,
        'events': events,
    }


def get_multi_nut_runtime_state() -> Dict[str, object]:
    """Return lightweight runtime info for top-bar/UI state."""
    count = enabled_targets_count()
    profile = get_monitoring_profile()
    has_multiple_targets = has_multiple_enabled_targets()
    return {
        'enabled_targets': count,
        'multi_enabled': profile == 'multi' and has_multiple_targets,
        'monitoring_profile': profile,
    }
