"""API routes of the webhook provider."""

from flask import jsonify, request

from core.auth import require_options_tab
from core.extranotifs.provider_routes import create_provider_blueprint

from .db import store
from .webhook import send_event_notification, test_notification


def create_blueprint():
    blueprint = create_provider_blueprint('webhook', 'webhook', store, test_notification)

    @blueprint.route('/send', methods=['POST'])
    @require_options_tab('webhook')
    def send_webhook_notification():
        """Send one event notification on request."""
        data = request.get_json(silent=True) or {}
        if not data.get('event_type'):
            return jsonify({"success": False, "message": "Event type is required"}), 400
        return jsonify(send_event_notification(data['event_type'], data.get('ups_name')))

    return blueprint
