"""Stored ntfy configurations."""

from core.extranotifs.provider_store import ProviderStore
from core.logger import system_logger as logger
from core.notifications import normalize_render_mode


class NtfyStore(ProviderStore):
    label = 'ntfy'
    model_name = 'NtfyConfig'
    channel = 'ntfy'
    secret_fields = ('password',)

    def unused_secrets(self, data):
        return ('password',) if data.get('use_auth') is False else ()

    def apply(self, config, data):
        config.server_type = data.get('server_type', config.server_type or 'ntfy.sh')
        config.server = data.get('server', config.server or 'https://ntfy.sh')
        config.topic = data.get('topic', config.topic or '')
        config.use_auth = bool(data.get('use_auth', config.use_auth))
        config.username = data.get('username', config.username or '')
        config.priority = data.get('priority', config.priority or 3)
        config.use_tags = bool(data.get('use_tags', config.use_tags))
        config.render_mode = normalize_render_mode(data.get('render_mode', config.render_mode))


store = NtfyStore(logger)
