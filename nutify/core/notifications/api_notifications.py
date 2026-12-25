"""API for per-target notification options shared by all channels."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from core.logger import system_logger as logger
from core.multi_nut.active_target import get_request_or_active_target_id

from .delay import MAX_DELAY_SECONDS, get_notification_delay, set_notification_delay


api_notifications = Blueprint('api_notifications', __name__, url_prefix='/api/notifications')


def _options(target_id: int) -> dict:
    from core.extranotifs.webpush.store import get_enabled_events

    return {
        'target_id': target_id,
        'delay_seconds': get_notification_delay(target_id),
        'max_delay_seconds': MAX_DELAY_SECONDS,
        'webpush_events': get_enabled_events(target_id),
    }


@api_notifications.route('/options', methods=['GET'])
def get_options():
    target_id = get_request_or_active_target_id()
    if target_id is None:
        return jsonify({'success': False, 'message': 'No UPS target is configured'}), 404
    return jsonify({'success': True, 'data': _options(target_id)})


@api_notifications.route('/options', methods=['POST'])
def save_options():
    from core.extranotifs.webpush.store import set_enabled_events

    target_id = get_request_or_active_target_id()
    if target_id is None:
        return jsonify({'success': False, 'message': 'No UPS target is configured'}), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'success': False, 'message': 'A JSON object is required'}), 400
    try:
        if 'delay_seconds' in payload:
            set_notification_delay(target_id, payload['delay_seconds'])
        if 'webpush_events' in payload:
            set_enabled_events(target_id, payload['webpush_events'])
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        logger.error("Could not save notification options: %s", exc, exc_info=True)
        return jsonify({'success': False, 'message': 'Could not save the notification options'}), 500
    return jsonify({'success': True, 'data': _options(target_id)})
