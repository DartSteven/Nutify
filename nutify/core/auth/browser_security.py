"""Browser-side protection: content policy and refusal of requests from other sites."""

from __future__ import annotations

from urllib.parse import urlsplit

from flask import jsonify, request

from core.socket_config import get_socketio_allowed_origins

_SAFE_METHODS = frozenset({'GET', 'HEAD', 'OPTIONS', 'TRACE'})
_PROTECTED_PREFIXES = ('/api/', '/auth/', '/nut_config/')

CONTENT_SECURITY_POLICY = {
    'default-src': "'self'",
    # Charts, dialogs and report previews set styles on single elements.
    'style-src': ["'self'", "'unsafe-inline'"],
    'img-src': ["'self'", 'data:', 'blob:'],
    'font-src': ["'self'", 'data:'],
    # Some browsers do not include WebSockets in 'self'.
    'connect-src': ["'self'", 'ws:', 'wss:'],
    'object-src': "'none'",
    'base-uri': "'self'",
    'frame-ancestors': "'self'",
}


def _own_hosts() -> set:
    hosts = {request.host, request.headers.get('X-Forwarded-Host', '').split(',')[0].strip()}
    hosts.update(urlsplit(origin).netloc for origin in get_socketio_allowed_origins() or ())
    return {host.lower() for host in hosts if host}


def comes_from_another_site() -> bool:
    """Return whether a browser sent this request for a page of another site.

    Clients that are not browsers send neither header and carry no cookies of
    the user, so they are not concerned.
    """
    fetch_site = request.headers.get('Sec-Fetch-Site')
    if fetch_site in ('same-origin', 'none'):
        return False
    origin = request.headers.get('Origin')
    if not origin:
        return fetch_site is not None
    return urlsplit(origin).netloc.lower() not in _own_hosts()


def init_browser_security(app) -> None:
    """Refuse changes requested by pages of other sites."""

    @app.before_request
    def _refuse_other_sites():
        if request.method in _SAFE_METHODS or not request.path.startswith(_PROTECTED_PREFIXES):
            return None
        if comes_from_another_site():
            return jsonify({'error': 'Request refused: it comes from another site'}), 403
        return None
