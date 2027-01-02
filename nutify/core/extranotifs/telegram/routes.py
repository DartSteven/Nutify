"""API routes of the Telegram provider."""

from core.extranotifs.provider_routes import create_provider_blueprint

from .db import store
from .telegram import test_notification


def create_blueprint():
    return create_provider_blueprint('telegram', 'extranotifs', store, test_notification)
