"""WebSocket used by the web interface to receive live updates."""

from flask import request, session
from flask_socketio import SocketIO

from core.logger import database_logger as logger
from core.socket_config import socketio_server_options

websocket = SocketIO()


@websocket.on('connect')
def handle_websocket_connect():
    """Accept only signed-in clients, unless authentication is disabled."""
    from core.auth import is_auth_disabled

    if not is_auth_disabled() and not session.get('user_id'):
        logger.warning("Rejected unauthenticated cache websocket connection - SID: %s", request.sid)
        return False
    logger.info("🟢 WebSocket client connected - SID: %s", request.sid)


@websocket.on('disconnect')
def handle_websocket_disconnect():
    """Log the end of a client connection."""
    logger.info("🔴 WebSocket client disconnected - SID: %s", request.sid)


def init_websocket(app):
    """Attach the WebSocket to the Flask app."""
    logger.info("🔌 Initializing UPS Cache WebSocket")
    websocket.init_app(app, async_mode='eventlet', **socketio_server_options())
    return websocket
