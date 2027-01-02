"""HTTP routes of the scheduled reports."""

from __future__ import annotations

from functools import wraps
import hashlib
import json
import time

from flask import current_app, jsonify, request

from core.db.ups import db
from core.logger import get_logger
from core.multi_nut.target_scope import apply_target_scope, resolve_settings_target_id

from .periods import parse_schedule_range_dates
from .scheduler import calculate_report_period
from .timing import parse_days, parse_time

logger = get_logger('scheduler')

REPORTS = ('energy', 'battery', 'power', 'voltage', 'events', 'ups_info')
PERIODS = (
    'yesterday', 'last_week', 'last_month', 'last_year', 'range',
    'daily', 'weekly', 'monthly', 'yearly',
)
DUPLICATE_TEST_SECONDS = 5
_last_test = {'fingerprint': None, 'at': 0.0}


class InvalidSchedule(ValueError):
    """The submitted schedule cannot be used."""


def _scope_target_id() -> int | None:
    return resolve_settings_target_id(request.args.get('target_id', type=int))


def _schedules():
    model = db.ModelClasses.ReportSchedule
    return apply_target_scope(model, model.query, _scope_target_id())


def _body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise InvalidSchedule('A JSON object is required')
    return data


def _failure(message, status):
    return jsonify({'success': False, 'message': str(message)}), status


def _handle_errors(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except InvalidSchedule as error:
            db.session.rollback()
            return _failure(error, 400)
        except Exception as error:
            db.session.rollback()
            logger.exception("Report schedule request failed")
            return _failure(error, 500)
    return wrapped


def _clean_reports(value) -> list[str]:
    names = value if isinstance(value, list) else str(value or '').split(',')
    reports = list(dict.fromkeys(str(name).strip() for name in names if str(name).strip()))
    unknown = [name for name in reports if name not in REPORTS]
    if unknown:
        raise InvalidSchedule(f"Unknown report types: {', '.join(unknown)}")
    if not reports:
        raise InvalidSchedule('No report types specified')
    return reports


def _clean_period(value) -> str:
    if value not in PERIODS:
        raise InvalidSchedule('Unknown period type')
    return value


def _clean_range(data, target_id):
    if not data.get('from_date') or not data.get('to_date'):
        raise InvalidSchedule('From and To dates are required for the range period')
    try:
        return parse_schedule_range_dates(
            data['from_date'],
            data['to_date'],
            target_id=target_id,
            fallback_tz=current_app.CACHE_TIMEZONE,
        )
    except ValueError as error:
        raise InvalidSchedule(f'Invalid date format: {error}') from error


def _clean_mail_config_id(value) -> int:
    try:
        config_id = int(value)
    except (TypeError, ValueError):
        raise InvalidSchedule('mail_config_id is required') from None
    model = db.ModelClasses.MailConfig
    if not model.query.filter(model.target_id.is_(None), model.id == config_id).first():
        raise InvalidSchedule(f'Mail configuration with ID {config_id} not found')
    return config_id


def _apply(schedule, data):
    """Validate the submitted fields and copy them to a schedule."""
    if 'time' in data:
        try:
            schedule.time = '{:02d}:{:02d}'.format(*parse_time(data['time']))
        except ValueError:
            raise InvalidSchedule('Time must use the HH:MM format') from None
        schedule.local_time = True
    if 'days' in data:
        schedule.days = ','.join(map(str, parse_days(data['days']))) or '*'
    if 'reports' in data:
        schedule.reports = ','.join(_clean_reports(data['reports']))
    if 'email' in data:
        schedule.email = data['email']
    if 'mail_config_id' in data:
        schedule.mail_config_id = _clean_mail_config_id(data['mail_config_id'])
    if 'period_type' in data:
        schedule.period_type = _clean_period(data['period_type'])
        if schedule.period_type == 'range':
            schedule.from_date, schedule.to_date = _clean_range(data, schedule.target_id)
    if 'enabled' in data:
        schedule.enabled = bool(data['enabled'])


def _is_repeated_test(data) -> bool:
    """Tell whether the same test was requested a moment ago, as by a double click."""
    fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    now = time.monotonic()
    repeated = (
        _last_test['fingerprint'] == fingerprint and now - _last_test['at'] < DUPLICATE_TEST_SECONDS
    )
    if not repeated:
        _last_test.update(fingerprint=fingerprint, at=now)
    return repeated


def register_scheduler_routes(app):
    """Register all scheduler-related routes"""

    @app.route('/api/settings/report/schedules', methods=['GET'])
    @_handle_errors
    def list_report_schedules():
        rows = _schedules().order_by(db.ModelClasses.ReportSchedule.id.asc()).all()
        return jsonify({'success': True, 'data': [row.to_dict() for row in rows]})

    @app.route('/api/settings/report/schedules', methods=['POST'])
    @_handle_errors
    def create_report_schedule():
        data = _body()
        for field in ('reports', 'period_type', 'mail_config_id'):
            if not data.get(field):
                raise InvalidSchedule(f'{field} is required')
        schedule = db.ModelClasses.ReportSchedule(target_id=_scope_target_id(), enabled=True)
        _apply(schedule, {**data, 'time': data.get('time') or '00:00', 'days': data.get('days')})
        db.session.add(schedule)
        db.session.commit()
        return jsonify({
            'success': True,
            'data': {**schedule.to_dict(), 'message': 'Schedule saved successfully'},
        })

    @app.route('/api/settings/report/schedules/<int:schedule_id>', methods=['GET', 'PUT', 'DELETE'])
    @_handle_errors
    def handle_report_schedule(schedule_id):
        schedule = _schedules().filter(db.ModelClasses.ReportSchedule.id == schedule_id).first()
        if not schedule:
            return _failure('Schedule not found', 404)
        if request.method == 'DELETE':
            db.session.delete(schedule)
            db.session.commit()
            return jsonify({'success': True, 'message': 'Schedule deleted successfully'})
        if request.method == 'PUT':
            _apply(schedule, _body())
            db.session.commit()
        return jsonify({'success': True, 'data': schedule.to_dict()})

    @app.route('/api/settings/report/schedules/test', methods=['POST'])
    @_handle_errors
    def test_schedule():
        """Send a report now with the submitted settings."""
        from core.report.report import report_manager

        data = _body()
        target_id = _scope_target_id()
        reports = _clean_reports(data.get('reports'))
        period_type = _clean_period(data.get('period_type') or 'yesterday')
        mail_config_id = _clean_mail_config_id(data.get('mail_config_id'))
        if period_type == 'range':
            from_date, to_date = _clean_range(data, target_id)
        else:
            from_date, to_date = calculate_report_period(period_type, target_id=target_id)
        if _is_repeated_test({**data, 'target_id': target_id}):
            return _failure('This report was just requested. Wait a few seconds and try again.', 429)

        sent = report_manager.generate_and_send_report(
            report_types=reports,
            email=None,
            from_date=from_date,
            to_date=to_date,
            period_type=period_type,
            id_email=mail_config_id,
            target_id=target_id,
        )
        if not sent:
            return _failure('Failed to send test report', 500)
        return jsonify({
            'success': True,
            'message': 'Test report sent successfully',
            'details': {
                'mail_config_id': mail_config_id,
                'from_date': from_date.isoformat(),
                'to_date': to_date.isoformat(),
                'reports': reports,
                'period_type': period_type,
            },
        })

    @app.route('/api/settings/report/disable', methods=['POST'])
    @_handle_errors
    def disable_report_scheduler():
        """Disable all report schedules"""
        _schedules().update({db.ModelClasses.ReportSchedule.enabled: False})
        db.session.commit()
        return jsonify(success=True, message="Report scheduler disabled successfully.")

    return app
