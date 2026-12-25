"""Shared access to the NUT command-line clients (``upscmd`` and ``upsrw``).

Passwords are written to the client's standard input, never to its argument
list, so they are not visible in the process table or in debug logs.
"""

from __future__ import annotations

import shlex
import subprocess
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from core.db.ups.utils import ups_config
from core.logger import ups_logger as logger
from core.settings import UPSMON_CONF_PATH

CLIENT_TIMEOUT_SECONDS = 20
_LOCAL_HOSTS = {'', 'localhost', '127.0.0.1', '::1', '[::1]'}
_AUTH_ERROR_MARKERS = (
    'access-denied',
    'access denied',
    'invalid-username',
    'invalid-password',
    'username-required',
    'password-required',
)

Credentials = Tuple[str, str]


class NutTargetError(RuntimeError):
    """Raised when the UPS addressed by a request cannot be determined."""


def _normalize_host(host: str) -> str:
    """Return a comparable host name; every local alias is the same server."""
    normalized = host.strip().lower()
    return 'localhost' if normalized in _LOCAL_HOSTS else normalized


@dataclass(frozen=True)
class NutEndpoint:
    """Address of one UPS on one NUT server."""

    ups_name: str
    host: str
    port: Optional[int] = None

    @property
    def spec(self) -> str:
        from core.multi_nut.connection import build_target_identifier

        return build_target_identifier(self.ups_name, self.host, self.port)

    @property
    def server(self) -> str:
        return _normalize_host(self.host)

    @property
    def is_local(self) -> bool:
        return self.server == 'localhost'


def resolve_endpoint(target_id: Optional[int] = None) -> NutEndpoint:
    """Return the endpoint of a monitored target, or the primary UPS when unset."""
    if target_id is not None:
        from core.multi_nut.storage import get_target_with_policy

        target, _policy = get_target_with_policy(int(target_id))
        if target is None:
            raise NutTargetError(f'UPS target {target_id} not found')
        return NutEndpoint(str(target.ups_name), str(target.host), int(target.port or 3493))

    if not ups_config.is_initialized():
        raise NutTargetError('UPS configuration not initialized')
    return NutEndpoint(str(ups_config.name), str(ups_config.host))


def _split_host(ups_spec: str) -> Tuple[str, str]:
    ups_name, _, address = ups_spec.partition('@')
    host = address.rsplit(':', 1)[0] if address.count(':') == 1 else address
    return ups_name, _normalize_host(host)


def _monitor_credentials(endpoint: NutEndpoint) -> List[Credentials]:
    """Return ``upsmon.conf`` credentials for the endpoint's server, exact UPS first."""
    exact: List[Credentials] = []
    same_host: List[Credentials] = []
    try:
        with open(UPSMON_CONF_PATH, 'r', encoding='utf-8') as config_file:
            lines = config_file.readlines()
    except OSError:
        return []

    for line in lines:
        try:
            parts = shlex.split(line, comments=True)
        except ValueError:
            continue
        # MONITOR <ups>@<host>[:<port>] <powervalue> <username> <password> <role>
        if len(parts) < 5 or parts[0].upper() != 'MONITOR':
            continue
        ups_name, host = _split_host(parts[1])
        if host != endpoint.server:
            continue
        (exact if ups_name == endpoint.ups_name else same_host).append((parts[3], parts[4]))
    return exact + same_host


def _admin_credentials() -> List[Credentials]:
    from core.db.nut_parser import get_nut_configuration

    config = get_nut_configuration() or {}
    username, password = config.get('admin_user'), config.get('admin_password')
    return [(str(username), str(password))] if username and password else []


def credential_candidates(endpoint: NutEndpoint) -> List[Credentials]:
    """Return credentials to try, in order, without duplicates.

    A local server is driven by the administrator from ``upsd.users``. A remote
    server has its own users, so the account configured for it comes first.
    """
    admin = _admin_credentials()
    monitor = _monitor_credentials(endpoint)
    ordered = admin + monitor if endpoint.is_local else monitor + admin
    return list(dict.fromkeys(ordered))


def run_client(arguments: Sequence[str], password: Optional[str] = None) -> subprocess.CompletedProcess:
    """Run one NUT client, feeding the password through standard input."""
    logger.debug('Running NUT client: %s', shlex.join(arguments))
    # The new session detaches the client from any terminal: getpass() would
    # otherwise prompt on /dev/tty instead of reading standard input.
    return subprocess.run(
        list(arguments),
        input=f'{password}\n' if password is not None else '',
        capture_output=True,
        text=True,
        timeout=CLIENT_TIMEOUT_SECONDS,
        start_new_session=True,
    )


def is_auth_error(result: subprocess.CompletedProcess) -> bool:
    """Return True when upsd refused the credentials, so nothing was executed."""
    message = f'{result.stdout}\n{result.stderr}'.lower()
    return result.returncode != 0 and any(marker in message for marker in _AUTH_ERROR_MARKERS)


def client_error(result: subprocess.CompletedProcess) -> str:
    """Return the client's error text without the password prompt."""
    text = (result.stderr or result.stdout or '').replace('Password:', '').strip()
    return text or f'NUT client exited with status {result.returncode}'


def run_authenticated(
    binary: str,
    arguments: Sequence[str],
    endpoint: NutEndpoint,
) -> subprocess.CompletedProcess:
    """Run an authenticated client, moving to the next account only when refused."""
    candidates = credential_candidates(endpoint)
    if not candidates:
        raise NutTargetError(
            f'No NUT credentials are configured for {endpoint.spec}. Add a user with SET and '
            'instant command permissions to upsd.users, or to the MONITOR line of this server.'
        )

    result = None
    for username, password in candidates:
        result = run_client([binary, '-u', username, *arguments], password=password)
        if not is_auth_error(result):
            break
        logger.warning("NUT user '%s' was refused by %s", username, endpoint.spec)
    return result
