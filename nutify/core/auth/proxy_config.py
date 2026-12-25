"""Environment-backed, fail-closed configuration of reverse-proxy sign-in."""

from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import os
import re
from typing import Mapping, Optional, Tuple
from urllib.parse import urlsplit


_TRUTHY = frozenset({'1', 'true', 'yes', 'on'})
_FALSY = frozenset({'0', 'false', 'no', 'off'})
_HEADER_NAME = re.compile(r'^[A-Za-z0-9-]{1,80}$')

# Header names set by common tools: user, stable identifier, email, groups, separator.
PRESETS = {
    'authelia': ('Remote-User', '', 'Remote-Email', 'Remote-Groups', ','),
    'authentik': ('X-authentik-username', 'X-authentik-uid', 'X-authentik-email', 'X-authentik-groups', '|'),
    'cloudflare': ('Cf-Access-Authenticated-User-Email', '', 'Cf-Access-Authenticated-User-Email', '', ','),
    'oauth2-proxy': ('X-Forwarded-Preferred-Username', 'X-Forwarded-User', 'X-Forwarded-Email', 'X-Forwarded-Groups', ','),
    'pangolin': ('Remote-User', 'Remote-User-Id', 'Remote-Email', 'Remote-Role', ','),
    'tailscale': ('Tailscale-User-Login', '', 'Tailscale-User-Login', '', ','),
    'custom': ('', '', '', '', ','),
}


@dataclass(frozen=True)
class ProxyAuthSettings:
    """Validated settings. Nothing is honored unless ``ready`` is true."""

    requested: bool
    preset: str
    trusted_networks: Tuple[object, ...]
    user_header: str
    id_header: str
    email_header: str
    groups_header: str
    groups_separator: str
    admin_groups: Tuple[str, ...]
    user_groups: Tuple[str, ...]
    allow_all_users: bool
    auto_provision: bool
    required: bool
    logout_url: str
    errors: Tuple[str, ...]

    @property
    def ready(self) -> bool:
        return self.requested and not self.errors

    @property
    def maps_roles(self) -> bool:
        return bool(self.admin_groups or self.user_groups)

    @property
    def issuer(self) -> str:
        return f'proxy:{self.preset}'

    def trusts(self, address: Optional[str]) -> bool:
        """Check the address of the TCP peer, never a forwarded header."""
        try:
            peer = ipaddress.ip_address(str(address or '').split('%', 1)[0])
        except ValueError:
            return False
        peer = getattr(peer, 'ipv4_mapped', None) or peer
        return any(peer.version == network.version and peer in network for network in self.trusted_networks)


def _networks(raw: str, errors: list) -> Tuple[object, ...]:
    networks = []
    for item in re.split(r'[,\s]+', raw):
        if not item:
            continue
        try:
            network = ipaddress.ip_network(item, strict=False)
        except ValueError:
            errors.append(f'PROXY_AUTH_TRUSTED_CIDRS contains an invalid network: {item[:60]}')
            continue
        if network.prefixlen == 0:
            errors.append('PROXY_AUTH_TRUSTED_CIDRS must not trust every address')
            continue
        networks.append(network)
    if not networks and not errors:
        errors.append('PROXY_AUTH_TRUSTED_CIDRS is required')
    return tuple(networks)


def load_proxy_settings(environ: Optional[Mapping[str, str]] = None) -> ProxyAuthSettings:
    source = os.environ if environ is None else environ
    errors: list = []

    def value(name: str, default: str = '') -> str:
        return str(source.get(f'PROXY_AUTH_{name}') or default).strip()

    def flag(name: str, default: bool = False) -> bool:
        raw = value(name).lower()
        if not raw:
            return default
        if raw not in _TRUTHY | _FALSY:
            errors.append(f'PROXY_AUTH_{name} must be true or false')
        return raw in _TRUTHY

    def groups(name: str) -> Tuple[str, ...]:
        items = (part.strip().casefold() for part in value(name).split(','))
        return tuple(dict.fromkeys(item for item in items if item))

    requested = flag('ENABLED')
    preset = value('PRESET', 'custom').lower()
    if preset not in PRESETS:
        errors.append(f"PROXY_AUTH_PRESET must be one of: {', '.join(sorted(PRESETS))}")
        preset = 'custom'
    user_header, id_header, email_header, groups_header, separator = PRESETS[preset]
    headers = {
        'USER_HEADER': value('USER_HEADER', user_header),
        'ID_HEADER': value('ID_HEADER', id_header),
        'EMAIL_HEADER': value('EMAIL_HEADER', email_header),
        'GROUPS_HEADER': value('GROUPS_HEADER', groups_header),
    }
    for name, header in headers.items():
        if header and not _HEADER_NAME.match(header):
            errors.append(f'PROXY_AUTH_{name} is not a valid header name')
    if not headers['USER_HEADER']:
        errors.append('PROXY_AUTH_USER_HEADER is required')

    admin_groups, user_groups = groups('ADMIN_GROUP'), groups('USER_GROUP')
    if (admin_groups or user_groups) and not headers['GROUPS_HEADER']:
        errors.append('PROXY_AUTH_GROUPS_HEADER is required to map groups to roles')

    logout_url = value('LOGOUT_URL')
    if logout_url:
        parsed = urlsplit(logout_url)
        local_path = logout_url.startswith('/') and not logout_url.startswith(('//', '/\\'))
        if not local_path and not (parsed.scheme in {'http', 'https'} and parsed.netloc):
            errors.append('PROXY_AUTH_LOGOUT_URL must be an HTTP(S) address or a path')

    networks = _networks(value('TRUSTED_CIDRS'), errors) if requested else ()
    return ProxyAuthSettings(
        requested=requested,
        preset=preset,
        trusted_networks=networks,
        user_header=headers['USER_HEADER'],
        id_header=headers['ID_HEADER'],
        email_header=headers['EMAIL_HEADER'],
        groups_header=headers['GROUPS_HEADER'],
        groups_separator=value('GROUPS_SEPARATOR', separator),
        admin_groups=admin_groups,
        user_groups=user_groups,
        allow_all_users=flag('ALLOW_ALL_USERS'),
        auto_provision=flag('AUTO_PROVISION', True),
        required=flag('REQUIRED'),
        logout_url=logout_url,
        errors=tuple(errors),
    )
