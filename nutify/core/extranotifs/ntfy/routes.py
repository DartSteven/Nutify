"""API routes of the ntfy provider."""

from core.extranotifs.provider_routes import create_provider_blueprint

from .db import store
from .ntfy import test_notification


def create_blueprint():
    return create_provider_blueprint('ntfy', 'extranotifs', store, test_notification)
