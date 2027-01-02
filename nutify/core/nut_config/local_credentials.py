"""Accounts of the NUT server that Nutify configures on this host."""

from __future__ import annotations

import os
import re
import secrets
from typing import Dict

from .monitor_lines import DEFAULT_USERNAME, escape_value, normalize_credential, split_words

DEFAULT_ADMIN_USERNAME = 'admin'

# Versions up to 0.4.1 wrote "upsmon <ups> = master". upsd does not know this
# form and refuses the login, so the account could not protect any computer.
_OLD_UPSMON_LINE = re.compile(
    r'^([ \t]*)upsmon[ \t]+[^\s=]+[ \t]*=[ \t]*(master|primary|slave|secondary)[ \t]*$', re.IGNORECASE)


def read_user_passwords(content: str) -> Dict[str, str]:
    """Return the password of every user of an upsd.users file."""
    passwords: Dict[str, str] = {}
    user = None
    for line in content.splitlines():
        text = line.strip()
        if text.startswith('[') and ']' in text:
            user = text[1:text.index(']')].strip()
            continue
        words, _comment = split_words(text.replace('=', ' ', 1))
        if user and len(words) == 2 and words[0].lower() == 'password':
            passwords[user] = words[1]
    return passwords


def _installed_passwords(config_dir: str) -> Dict[str, str]:
    try:
        with open(os.path.join(config_dir, 'upsd.users'), encoding='utf-8') as users_file:
            return read_user_passwords(users_file.read())
    except (OSError, UnicodeDecodeError):
        return {}


def with_local_credentials(data: Dict[str, object], nut_mode: str, config_dir: str) -> Dict[str, object]:
    """Return the setup data with every local NUT password filled in.

    A password that is not given stays the installed one, so clients of this
    server keep working after a new setup; without one it is random.
    """
    if nut_mode not in ('standalone', 'netserver'):
        return data
    installed = _installed_passwords(config_dir)
    completed = dict(data)
    for prefix, name_key, default_name in (
        ('monitor', 'monitor_username', DEFAULT_USERNAME),
        ('admin', 'admin_user', DEFAULT_ADMIN_USERNAME),
    ):
        name = normalize_credential(completed.get(name_key), default_name)
        completed[name_key] = name
        completed[f'{prefix}_password'] = normalize_credential(
            completed.get(f'{prefix}_password'), installed.get(name) or secrets.token_urlsafe(18))
    return completed


def repair_upsmon_lines(content: str) -> str:
    """Rewrite old upsmon permissions in the form that upsd accepts, once per user."""
    lines = []
    written = set()
    for line in content.splitlines(keepends=True):
        if line.lstrip().startswith('['):
            written.clear()
        old = _OLD_UPSMON_LINE.match(line.rstrip('\r\n'))
        if old:
            role = 'primary' if old.group(2).lower() in ('master', 'primary') else 'secondary'
            if role in written:
                continue
            written.add(role)
            line = f'{old.group(1)}upsmon {role}\n'
        lines.append(line)
    return ''.join(lines)


def repair_installed_accounts(users_path: str) -> bool:
    """Repair the installed upsd.users file; return whether it changed."""
    if not os.path.exists(users_path):
        return False
    with open(users_path, encoding='utf-8') as users_file:
        content = users_file.read()
    repaired = repair_upsmon_lines(content)
    if repaired == content:
        return False
    with open(users_path, 'w', encoding='utf-8') as users_file:
        users_file.write(repaired)
    return True


def ensure_monitor_account(content: str, username: str, password: str) -> str:
    """Return upsd.users with the account that upsmon uses for every local UPS."""
    if username in read_user_passwords(content):
        return repair_upsmon_lines(content)
    before = f'{content.rstrip()}\n\n' if content.strip() else ''
    return f'{before}[{username}]\n    password = "{escape_value(password)}"\n    upsmon primary\n'
