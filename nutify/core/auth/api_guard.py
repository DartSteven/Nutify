"""Centralized API security guard for session and admin enforcement.

This module applies a single request-level security policy for API routes
so that endpoints are not left public by omission.
"""

from __future__ import annotations

import os
from collections.abc import Iterable

from flask import jsonify, request

from . import (
    current_user_has_options_tab,
    current_user_has_permission,
    is_admin,
    is_auth_disabled,
    is_authenticated,
    is_login_configured,
)
from .api_policy import AccessRule, resolve_access


_PUBLIC_ALWAYS_PATHS = frozenset(
    {
        '/api/frontend/bootstrap',
        '/api/nut_event',
    }
)

# Live UPS data, public only when PUBLIC_UPS_DATA_API is enabled.
_OPTIONAL_PUBLIC_PATH = '/api/data/all'

_SETUP_BOOTSTRAP_PATHS = frozenset(
    {
        '/api/options/options-from-initial-setup',
        '/nut_config/api/restart',
        '/nut_config/api/delete-config',
    }
)

_SETUP_BOOTSTRAP_PREFIXES = (
    '/nut_config/api/setup/',
)

_GUARDED_PREFIXES = (
    '/api/',
    '/nut_config/api/',
)

def _is_guarded_path(path: str) -> bool:
    normalized = str(path or '').strip()
    if not normalized:
        return False
    return normalized.startswith(_GUARDED_PREFIXES)


def _is_setup_bootstrap_path(path: str) -> bool:
    normalized = str(path or '').strip()
    if not normalized:
        return False
    if normalized in _SETUP_BOOTSTRAP_PATHS:
        return True
    return normalized.startswith(_SETUP_BOOTSTRAP_PREFIXES)


def _is_public_path(path: str) -> bool:
    if path == _OPTIONAL_PUBLIC_PATH:
        return os.getenv('PUBLIC_UPS_DATA_API', '').strip().lower() in {'1', 'true', 'yes', 'on'}
    return path in _PUBLIC_ALWAYS_PATHS


def _denial_message(rule: AccessRule) -> str | None:
    """Return why the current user may not use the rule, or None when allowed."""
    if rule.kind == 'admin' and not is_admin():
        return 'Admin privileges required'
    if rule.kind == 'permission' and not current_user_has_permission(rule.names[0]):
        return f'Permission required: {rule.names[0]}'
    if rule.kind == 'tab' and not current_user_has_options_tab(*rule.names):
        return f"Settings tab required: {' or '.join(rule.names)}"
    return None


def classify_route_access(path: str, methods: Iterable[str] | None):
    """Return access metadata inferred from centralized guard rules."""
    normalized_path = str(path or '').strip()

    if _is_public_path(normalized_path):
        if normalized_path == '/api/nut_event':
            return (
                'token',
                'Token: X-Nutify-Token',
                'Requires callback token header and rejects unsigned callbacks',
            )
        return ('public', 'Public', 'Available without signing in')

    if not _is_guarded_path(normalized_path):
        return None

    rule = resolve_access(normalized_path, methods)
    if rule.kind == 'admin':
        return ('admin', 'Admin only', 'Requires authenticated admin session')
    if rule.kind == 'permission':
        return (
            'permission',
            f'Permission: {rule.names[0]}',
            'Requires authenticated user with page permission',
        )
    if rule.kind == 'tab':
        return (
            'permission',
            f"Settings tab: {' or '.join(rule.names)}",
            'Requires an administrator or a user who was granted this settings tab',
        )
    return ('session', 'Private (session)', 'Requires authenticated user session')


def register_api_request_guard(app):
    """Register centralized API protection guard once."""
    if app.extensions.get('nutify_api_guard_initialized'):
        return

    @app.before_request
    def _enforce_api_security():
        request_path = str(request.path or '').strip()
        if not _is_guarded_path(request_path) or _is_public_path(request_path):
            return None

        if is_auth_disabled():
            return None

        if not is_login_configured():
            if _is_setup_bootstrap_path(request_path):
                return None
            return jsonify({'error': 'Login system not configured'}), 503

        if not is_authenticated():
            return jsonify({'error': 'Authentication required'}), 401

        denial = _denial_message(resolve_access(request_path, {request.method}))
        if denial:
            return jsonify({'error': denial}), 403
        return None

    app.extensions['nutify_api_guard_initialized'] = True
