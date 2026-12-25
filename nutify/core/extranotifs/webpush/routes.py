"""API used by browsers to register themselves for notifications."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from core.auth import get_current_user, is_admin
from core.logger import system_logger as logger

from . import store
from .sender import send_test_notification


api_webpush = Blueprint('api_webpush', __name__, url_prefix='/api/webpush')


def _user_id():
    user = get_current_user() or {}
    return user.get('id')


def _device_scope():
    """Administrators manage every device, other users only their own."""
    return None if is_admin() else _user_id()


@api_webpush.route('/status', methods=['GET'])
def webpush_status():
    try:
        return jsonify({
            'success': True,
            'data': {
                'public_key': store.server_public_key(),
                'devices': store.list_devices(_device_scope()),
            },
        })
    except Exception as exc:
        logger.error("Could not read Web Push status: %s", exc, exc_info=True)
        return jsonify({'success': False, 'message': 'Browser notifications are not available'}), 500


@api_webpush.route('/subscriptions', methods=['POST'])
def subscribe():
    user_id = _user_id()
    payload = request.get_json(silent=True)
    if user_id is None or not isinstance(payload, dict):
        return jsonify({'success': False, 'message': 'A JSON object is required'}), 400
    try:
        row = store.save_subscription(user_id, payload.get('subscription'), payload.get('label'))
        return jsonify({'success': True, 'data': {'id': row.id}})
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        logger.error("Could not save Web Push device: %s", exc, exc_info=True)
        return jsonify({'success': False, 'message': 'Could not register this device'}), 500


@api_webpush.route('/subscriptions/<int:device_id>', methods=['DELETE'])
def unsubscribe(device_id):
    if not store.delete_device(device_id, _device_scope()):
        return jsonify({'success': False, 'message': 'Device not found'}), 404
    return jsonify({'success': True})


@api_webpush.route('/subscriptions/<int:device_id>/test', methods=['POST'])
def test_device(device_id):
    if device_id not in {device['id'] for device in store.list_devices(_device_scope())}:
        return jsonify({'success': False, 'message': 'Device not found'}), 404
    result = send_test_notification(device_id)
    return jsonify(result), 200 if result['success'] else 502
