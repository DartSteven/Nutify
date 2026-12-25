"""API of the home page overview."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify

from core.logger import energy_logger as logger
from core.multi_nut.active_target import get_request_or_active_target_id

from .builder import build_overview


api_overview = Blueprint('api_overview', __name__, url_prefix='/api')


@api_overview.route('/overview', methods=['GET'])
def overview():
    """History of the requested or active UPS, aggregated for the home page."""
    target_id = get_request_or_active_target_id()
    if target_id is None:
        return jsonify({'success': False, 'message': 'No UPS target is configured'}), 404
    try:
        return jsonify({'success': True, 'data': build_overview(target_id, current_app.CACHE_TIMEZONE)})
    except Exception as exc:
        logger.error("Could not build the overview of target %s: %s", target_id, exc, exc_info=True)
        return jsonify({'success': False, 'message': 'Could not load the overview'}), 500
