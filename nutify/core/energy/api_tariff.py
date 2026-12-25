"""API for time-of-use prices and period comparisons."""

from __future__ import annotations

from datetime import datetime

from flask import Blueprint, current_app, jsonify, request

from core.logger import energy_logger as logger
from core.multi_nut.active_target import get_request_or_active_target_id
from core.multi_nut.analytics import get_powerflow_settings
from core.multi_nut.domain_proxy import _currency_symbol, _resolve_target_timezone
from core.options.tariff import get_tariff_document, load_tariff, save_tariff_document

from .comparisons import build_comparisons, forget_comparisons


api_tariff = Blueprint('api_tariff', __name__, url_prefix='/api/energy')


def _no_target():
    return jsonify({'success': False, 'message': 'No UPS target is configured'}), 404


@api_tariff.route('/tariff', methods=['GET'])
def get_tariff():
    target_id = get_request_or_active_target_id()
    if target_id is None:
        return _no_target()
    return jsonify({'success': True, 'data': get_tariff_document(target_id)})


@api_tariff.route('/tariff', methods=['POST'])
def save_tariff():
    target_id = get_request_or_active_target_id()
    if target_id is None:
        return _no_target()
    try:
        document = save_tariff_document(target_id, request.get_json(silent=True))
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception as exc:
        logger.error("Could not save the tariff: %s", exc, exc_info=True)
        return jsonify({'success': False, 'message': 'Could not save the electricity prices'}), 500
    forget_comparisons(target_id)
    return jsonify({'success': True, 'data': document})


@api_tariff.route('/rate', methods=['GET'])
def current_rate():
    """Price in force now, readable by every signed-in user."""
    target_id = get_request_or_active_target_id()
    if target_id is None:
        return _no_target()
    currency, base_price, _ = get_powerflow_settings(target_id=target_id)
    tariff = load_tariff(target_id, base_price)
    now = datetime.now(_resolve_target_timezone(target_id, current_app.CACHE_TIMEZONE))
    rule = tariff.rule_at(now)
    return jsonify({'success': True, 'data': {
        'price_per_kwh': tariff.price_at(now),
        'period_name': rule['name'] if rule else '',
        'time_of_use': tariff.active,
        'currency': currency,
        'currency_symbol': _currency_symbol(currency),
    }})


@api_tariff.route('/comparisons', methods=['GET'])
def comparisons():
    target_id = get_request_or_active_target_id()
    if target_id is None:
        return _no_target()
    return jsonify({'success': True, 'data': build_comparisons(target_id, current_app.CACHE_TIMEZONE)})
