"""API routes shared by the ntfy, Telegram, and webhook providers."""

from flask import Blueprint, jsonify, request

from core.auth import require_options_tab


def _result(result, error_status=400):
    return jsonify(result), 200 if result.get('success') else error_status


def _json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _not_found():
    return jsonify({"success": False, "message": "Configuration not found"}), 404


def create_provider_blueprint(channel, options_tab, store, test_notification):
    """Return the configuration, test, and event routing endpoints of one provider."""
    blueprint = Blueprint(channel, __name__, url_prefix=f'/api/{channel}')
    requires_tab = require_options_tab(options_tab)

    def run_test(config):
        if request.args.get('target_id'):
            config['target_id'] = request.args['target_id']
        return jsonify(test_notification(config, request.args.get('event_type')))

    @blueprint.route('/configs', methods=['GET'])
    @requires_tab
    def list_configs():
        return jsonify({"success": True, "configs": store.list_configs()})

    @blueprint.route('/config/<int:config_id>', methods=['GET'])
    @requires_tab
    def get_config(config_id):
        config = store.get_config(config_id)
        return jsonify({"success": True, "config": config}) if config else _not_found()

    @blueprint.route('/config', methods=['POST'])
    @requires_tab
    def save_config():
        return _result(store.save_config(_json_body()))

    @blueprint.route('/config/<int:config_id>', methods=['POST'])
    @requires_tab
    def update_config(config_id):
        if not store.get_config(config_id):
            return _not_found()
        return _result(store.save_config({**_json_body(), 'id': config_id}))

    @blueprint.route('/config/<int:config_id>', methods=['DELETE'])
    @requires_tab
    def delete_config(config_id):
        return _result(store.delete_config(config_id), 404)

    @blueprint.route('/config/<int:config_id>/default', methods=['POST'])
    @requires_tab
    def set_default_config(config_id):
        return _result(store.set_default_config(config_id), 404)

    @blueprint.route('/test', methods=['POST'])
    @requires_tab
    def test_form():
        return run_test(store.with_saved_secrets(_json_body()))

    @blueprint.route('/test/<int:config_id>', methods=['POST'])
    @requires_tab
    def test_config(config_id):
        config = store.get_config(config_id, include_secrets=True)
        return run_test(config) if config else _not_found()

    @blueprint.route('/settings', methods=['GET'])
    @requires_tab
    def get_settings():
        target_id = request.args.get('target_id', type=int)
        return jsonify({"success": True, "settings": store.get_routes(target_id)})

    @blueprint.route('/setting', methods=['POST'])
    @requires_tab
    def save_setting():
        target_id = request.args.get('target_id', type=int)
        return _result(store.save_route(_json_body(), target_id))

    return blueprint
