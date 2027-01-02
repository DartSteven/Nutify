"""Access rules of the HTTP API.

Reading monitoring data needs a signed-in user. Every write is reserved to
administrators unless a rule below opens it, so a new endpoint is protected
even when nobody thinks about its permissions.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple

_SAFE_METHODS = frozenset({'GET', 'HEAD', 'OPTIONS'})


class AccessRule(NamedTuple):
    """Access needed by a request: kind is session, permission, tab or admin."""

    kind: str
    names: tuple[str, ...] = ()


SESSION = AccessRule('session')
ADMIN = AccessRule('admin')

# Settings areas an administrator can delegate to a user. The second value tells
# whether reading needs the grant too, because the answer holds private data.
_TAB_RULES = (
    ('/api/settings/mail', ('email',), True),
    ('/api/settings/nutify', ('email',), False),
    ('/api/settings/report', ('email',), False),
    ('/api/settings/test-notification', ('email',), True),
    ('/api/report/send', ('email',), False),
    ('/api/notifications/', ('email', 'extranotifs', 'webhook'), True),
    ('/api/ntfy/', ('extranotifs',), True),
    ('/api/telegram/', ('extranotifs',), True),
    ('/api/webhook/', ('webhook',), True),
    ('/api/options/database/', ('database',), True),
    ('/api/database/', ('database',), True),
    ('/api/options/logs', ('log',), True),
    ('/api/logs', ('log',), True),
    ('/api/log/', ('log',), True),
    ('/api/settings/log', ('log',), True),
    ('/api/settings/variables', ('powerflow', 'options'), False),
    ('/api/settings/polling-interval', ('powerflow', 'options'), False),
    ('/api/settings/operations', ('operations',), False),
    ('/api/multi-nut/renamer/', ('renamer',), False),
)

DELEGABLE_TABS = (
    'email',
    'extranotifs',
    'webhook',
    'powerflow',
    'options',
    'database',
    'log',
    'renamer',
    'operations',
)

# Sections whose API needs the same permission as their page, for every method.
_PAGE_RULES = (
    ('/api/upscmd/', 'command'),
)

# Writes that belong to normal use of a page.
_USER_WRITE_RULES = (
    ('/api/events/acknowledge', AccessRule('permission', ('events',))),
    ('/api/upsmon/events/', AccessRule('permission', ('events',))),
    ('/api/table/events', AccessRule('permission', ('events',))),
    ('/api/events/search', AccessRule('permission', ('events',))),
    ('/api/multi-nut/active-target', SESSION),
    ('/api/webpush/subscriptions', SESSION),
    ('/api/report/generate', SESSION),
)

_ADMIN_PREFIXES = (
    '/api/advanced/',
    '/api/nut/',
    '/nut_config/api/',
)

_ADMIN_READ_PATHS = frozenset(
    {
        '/api/restart',
        '/api/settings',
        '/api/settings/reload',
        '/api/device/profile',
        '/api/energy/tariff',
    }
)


def resolve_access(path: str, methods: Iterable[str] | None = None) -> AccessRule:
    """Return the access rule of one API path and its methods."""
    normalized = str(path or '').strip()
    writes = bool({str(method or '').upper() for method in (methods or ())} - _SAFE_METHODS - {''})

    if normalized in _ADMIN_READ_PATHS or normalized.startswith(_ADMIN_PREFIXES):
        return ADMIN
    for prefix, permission in _PAGE_RULES:
        if normalized.startswith(prefix):
            return AccessRule('permission', (permission,))
    for prefix, tabs, protects_reads in _TAB_RULES:
        if normalized.startswith(prefix) and (writes or protects_reads):
            return AccessRule('tab', tabs)
    if not writes:
        return SESSION
    for prefix, rule in _USER_WRITE_RULES:
        if normalized.startswith(prefix):
            return rule
    return ADMIN
