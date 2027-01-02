"""Stored webhook configurations."""

import json

from core.extranotifs.provider_store import ProviderStore
from core.logger import webhook_logger as logger
from core.notifications import normalize_render_mode


class WebhookStore(ProviderStore):
    label = 'webhook'
    model_name = 'WebhookConfig'
    channel = 'webhook'
    secret_fields = ('auth_password', 'auth_token')

    def unused_secrets(self, data):
        return {
            'none': ('auth_password', 'auth_token'),
            'basic': ('auth_token',),
            'bearer': ('auth_password',),
        }.get(data.get('auth_type'), ())

    def apply(self, config, data):
        config.display_name = data.get('name', config.display_name or 'New Webhook')
        config.url = data.get('url', config.url or '')
        config.server_type = data.get('server_type', config.server_type or 'custom')
        config.auth_type = data.get('auth_type', config.auth_type or 'none')
        config.auth_username = data.get('auth_username', config.auth_username or '')
        config.content_type = data.get('content_type', config.content_type or 'application/json')
        headers = data.get('custom_headers', config.custom_headers or '')
        config.custom_headers = json.dumps(headers) if isinstance(headers, dict) else headers
        config.render_mode = normalize_render_mode(data.get('render_mode', config.render_mode))
        config.include_ups_data = bool(
            data.get('include_ups_data', config.include_ups_data is not False)
        )
        config.verify_ssl = bool(data.get('verify_ssl', config.verify_ssl is not False))


store = WebhookStore(logger)
