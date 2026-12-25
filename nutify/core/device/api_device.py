"""API for device details, user-entered facts and measurement trends."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from core.logger import system_logger as logger
from core.multi_nut.active_target import get_request_or_active_target_id

from .details import build_details
from .measurements import TREND_GROUPS
from .profile import get_device_profile, set_device_profile
from .trends import build_trends
from .variables import latest_variables


api_device = Blueprint('api_device', __name__, url_prefix='/api/device')


def _details(target_id: int) -> dict:
    variables, online = latest_variables(target_id)
    return build_details(variables, get_device_profile(target_id), online)


def _no_target():
    return jsonify({'success': False, 'message': 'No UPS target is configured'}), 404


@api_device.route('/details', methods=['GET'])
def device_details():
    target_id = get_request_or_active_target_id()
    if target_id is None:
        return _no_target()
    return jsonify({'success': True, 'data': _details(target_id)})


@api_device.route('/profile', methods=['POST'])
def save_device_profile():
    target_id = get_request_or_active_target_id()
    if target_id is None:
        return _no_target()
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'success': False, 'message': 'A JSON object is required'}), 400
    try:
        set_device_profile(target_id, payload)
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        logger.error("Could not save the device profile: %s", exc, exc_info=True)
        return jsonify({'success': False, 'message': 'Could not save the device details'}), 500
    return jsonify({'success': True, 'data': _details(target_id)})


@api_device.route('/trends', methods=['GET'])
def device_trends():
    target_id = get_request_or_active_target_id()
    if target_id is None:
        return _no_target()
    requested = {item.strip() for item in request.args.get('groups', '').split(',') if item.strip()}
    groups = requested & set(TREND_GROUPS) if requested else set(TREND_GROUPS)
    metrics = build_trends(
        target_id,
        groups,
        current_app.CACHE_TIMEZONE,
        period=request.args.get('period', 'today'),
        from_time=request.args.get('from_time'),
        to_time=request.args.get('to_time'),
        selected_date=request.args.get('selected_date'),
        selected_day=request.args.get('selected_day'),
    )
    return jsonify({'success': True, 'data': {'metrics': metrics}})
