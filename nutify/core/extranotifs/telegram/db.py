"""Stored Telegram configurations."""

from core.extranotifs.provider_store import ProviderStore
from core.logger import system_logger as logger
from core.notifications import normalize_render_mode

_VALID_PARSE_MODES = {'HTML', 'MARKDOWN', 'MARKDOWNV2', 'NONE'}


class TelegramStore(ProviderStore):
    label = 'Telegram'
    model_name = 'TelegramConfig'
    channel = 'telegram'
    secret_fields = ('bot_token', 'chat_id')

    def validate_new(self, data):
        if not str(data.get('bot_token') or '').strip():
            return "Telegram bot token is required"
        if not str(data.get('chat_id') or '').strip():
            return "Telegram chat ID is required"
        return None

    def apply(self, config, data):
        name = data.get('name') or data.get('display_name') or config.display_name or 'Telegram'
        config.display_name = str(name).strip() or 'Telegram'
        config.disable_web_preview = bool(data.get('disable_web_preview', config.disable_web_preview))
        config.render_mode = normalize_render_mode(data.get('render_mode', config.render_mode))
        parse_mode = str(data.get('parse_mode', config.parse_mode) or '').strip().upper()
        if config.render_mode == 'graphic' or parse_mode not in _VALID_PARSE_MODES:
            parse_mode = 'HTML'
        config.parse_mode = parse_mode


store = TelegramStore(logger)
