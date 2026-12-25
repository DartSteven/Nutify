"""Sign in users that a trusted reverse proxy has already authenticated.

The proxy is trusted only by the address of its TCP connection. It must remove
the identity headers sent by clients before it adds its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from email.header import decode_header, make_header
import hashlib
from typing import Optional, Tuple
import unicodedata
from urllib.parse import unquote, urlsplit

from flask import current_app, jsonify, request, session, url_for

from . import (
    is_auth_disabled,
    is_authenticated,
    is_login_configured,
    login_authenticated_user,
    logout_user,
    require_admin,
)
from .oidc_identity import OIDCIdentityError, link_existing_user, provision_oidc_user
from .proxy_config import ProxyAuthSettings, load_proxy_settings


_EXTENSION = 'nutify_proxy_auth'
_METHOD = 'proxy'
_SAFE_METHODS = frozenset({'GET', 'HEAD', 'OPTIONS'})
# Static files and the local event callback never carry a user session.
_IGNORED_PREFIXES = ('/frontend-dist/', '/static/', '/api/nut_event')
_IGNORED_PATHS = frozenset({'/manifest.webmanifest', '/service-worker.js'})
_LOGIN_PATHS = frozenset({'/auth/login', '/auth/api/login'})


@dataclass(frozen=True)
class ProxyClaims:
    """Identity in the shape shared with OpenID Connect provisioning."""

    issuer: str
    subject: str
    username: str
    email: str
    role: str
    fingerprint: str


class ProxyAccessDenied(Exception):
    """The proxy identity is not allowed to use Nutify."""


def _decode(value: str) -> str:
    """Decode RFC 2047 or percent-encoded names. Used for display only."""
    text = value
    try:
        if '=?' in value:
            text = str(make_header(decode_header(value)))
        elif not value.isascii():
            # WSGI exposes header bytes as Latin-1.
            text = value.encode('latin-1').decode('utf-8')
        elif '%' in value:
            text = unquote(value, errors='strict')
    except (LookupError, UnicodeError, ValueError):
        text = value
    text = unicodedata.normalize('NFKC', text).strip()
    return ''.join(character for character in text if not unicodedata.category(character).startswith('C'))


def _header(name: str) -> str:
    return request.headers.get(name, '').strip() if name else ''


def _groups(settings: ProxyAuthSettings) -> Tuple[str, ...]:
    parts = _header(settings.groups_header).split(settings.groups_separator)
    return tuple(sorted({part.strip().casefold() for part in parts if part.strip()}))


def _role(settings: ProxyAuthSettings, groups: Tuple[str, ...]) -> str:
    """Return the mapped role, or an empty string when no mapping is configured."""
    if not settings.maps_roles:
        return ''
    if set(groups) & set(settings.admin_groups):
        return 'administrator'
    if set(groups) & set(settings.user_groups) or settings.allow_all_users:
        return 'user'
    raise ProxyAccessDenied('the user is not in an authorized group')


def read_claims(settings: ProxyAuthSettings) -> Optional[ProxyClaims]:
    """Return the identity forwarded by a trusted proxy, or None."""
    raw_user = _header(settings.user_header)
    stable_id = _header(settings.id_header)
    if not (raw_user or stable_id) or not settings.trusts(request.remote_addr):
        return None
    groups = _groups(settings)
    subject = f'id:{stable_id}' if stable_id else f'user:{raw_user}'
    if len(subject) > 255:
        subject = f'sha256:{hashlib.sha256(subject.encode("utf-8")).hexdigest()}'
    username = _decode(raw_user or stable_id)[:100]
    if not username:
        return None
    fingerprint = hashlib.sha256('\0'.join((settings.issuer, subject, *groups)).encode('utf-8')).hexdigest()
    return ProxyClaims(
        issuer=settings.issuer,
        subject=subject,
        username=username,
        email=_decode(_header(settings.email_header))[:320],
        role=_role(settings, groups),
        fingerprint=fingerprint,
    )


def _is_cross_site() -> bool:
    """Detect a write started by another website in the user's browser."""
    fetch_site = request.headers.get('Sec-Fetch-Site', '').strip().lower()
    if fetch_site:
        return fetch_site not in {'same-origin', 'none'}
    origin = request.headers.get('Origin', '').strip()
    if not origin:
        return False
    hosts = {request.host, request.headers.get('X-Forwarded-Host', '').strip()}
    return urlsplit(origin).netloc not in hosts


def _establish_session(settings: ProxyAuthSettings, claims: ProxyClaims) -> None:
    resolve = provision_oidc_user if settings.auto_provision else link_existing_user
    user = resolve(claims)
    if login_authenticated_user(user, auth_method=_METHOD):
        session['proxy_identity'] = claims.fingerprint


def _refuse(message: str, status: int):
    if request.path.startswith(('/api/', '/auth/api/', '/nut_config/api/')) or request.is_json:
        return jsonify({'error': message}), status
    return message, status, {'Content-Type': 'text/plain; charset=utf-8'}


def _sign_in_from_proxy(settings: ProxyAuthSettings, logger) -> str:
    """Bring the session in line with the forwarded identity. Return a refusal reason."""
    proxied = session.get('auth_method') == _METHOD
    try:
        claims = read_claims(settings)
        if claims is None:
            if proxied:
                logout_user()
            return ''
        if proxied and session.get('proxy_identity') == claims.fingerprint and is_authenticated():
            return ''
        if proxied:
            logout_user()
        elif is_authenticated():
            return ''
        _establish_session(settings, claims)
        return ''
    except (ProxyAccessDenied, OIDCIdentityError) as exc:
        logger.warning("Proxy sign-in refused: %s", exc)
        if proxied:
            logout_user()
        return 'This account is not allowed to use Nutify'


def get_proxy_settings() -> Optional[ProxyAuthSettings]:
    return current_app.extensions.get(_EXTENSION)


def describe_settings(settings: ProxyAuthSettings) -> dict:
    return {
        'requested': settings.requested,
        'ready': settings.ready,
        'errors': list(settings.errors) if settings.requested else [],
        'preset': settings.preset,
        'trusted_networks': [str(network) for network in settings.trusted_networks],
        'headers': {
            'user': settings.user_header,
            'id': settings.id_header,
            'email': settings.email_header,
            'groups': settings.groups_header,
        },
        'admin_groups': list(settings.admin_groups),
        'user_groups': list(settings.user_groups),
        'allow_all_users': settings.allow_all_users,
        'auto_provision': settings.auto_provision,
        'required': settings.required,
        'logout_url': settings.logout_url,
        # Helps to find the address that belongs in the trusted list.
        'peer_address': request.remote_addr or '',
        'peer_trusted': settings.trusts(request.remote_addr),
    }


def init_proxy_auth(app, logger) -> None:
    """Load the settings and register the per-request check once."""
    if _EXTENSION in app.extensions:
        return
    settings = load_proxy_settings()
    app.extensions[_EXTENSION] = settings
    if not settings.requested:
        return
    if not settings.ready:
        logger.error("Proxy sign-in stays disabled: %s", '; '.join(settings.errors))
        return
    if not app.config.get('SESSION_COOKIE_SAMESITE'):
        app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

    @app.before_request
    def _apply_proxy_identity():
        path = request.path
        if path in _IGNORED_PATHS or path.startswith(_IGNORED_PREFIXES):
            return None
        if is_auth_disabled() or not is_login_configured():
            return None

        if path in _LOGIN_PATHS and not settings.required:
            wants_local = request.method == 'POST' or request.args.get('local') == '1'
            if wants_local:
                if session.get('auth_method') == _METHOD:
                    logout_user()
                session['local_login'] = True
                return None
            session.pop('local_login', None)
        if not settings.required and session.get('local_login') and session.get('auth_method') is None:
            return None

        refusal = _sign_in_from_proxy(settings, logger)
        if settings.required and (refusal or session.get('auth_method') != _METHOD):
            return _refuse(refusal or 'Sign in through the reverse proxy', 403 if refusal else 401)
        if (
            session.get('auth_method') == _METHOD
            and request.method not in _SAFE_METHODS
            and _is_cross_site()
        ):
            return _refuse('Cross-site request refused', 403)
        return None

    logger.info("Proxy sign-in enabled for %d trusted network(s)", len(settings.trusted_networks))


def register_proxy_routes(blueprint) -> None:
    @blueprint.get('/api/admin/proxy')
    @require_admin
    def proxy_admin_get():
        return jsonify({'success': True, 'data': describe_settings(get_proxy_settings() or load_proxy_settings())})


def logout_destination() -> str:
    """Where the browser goes after signing out. Call it before clearing the session."""
    settings = get_proxy_settings()
    if settings and settings.ready and settings.logout_url and session.get('auth_method') == _METHOD:
        return settings.logout_url
    return url_for('auth.login')
