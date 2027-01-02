"""Read and write the MONITOR and NOTIFYCMD lines of upsmon.conf."""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

DEFAULT_USERNAME = 'monuser'
DEFAULT_PASSWORD = 'monpass'
DEFAULT_ROLE = 'slave'
# NUT 2.8 renamed master/slave to primary/secondary and still accepts both.
MONITOR_ROLES = ('master', 'slave', 'primary', 'secondary')

_NEEDS_QUOTES = re.compile(r'[\s#"\\=\[\]]')
_CONTROL_CHARACTERS = re.compile(r'[\x00-\x1f\x7f]')
_NOTIFYCMD = re.compile(r"(?im)^[ \t]*NOTIFYCMD[ \t]+.+$")
_SHUTDOWNCMD = re.compile(r"(?im)^[ \t]*SHUTDOWNCMD[ \t]+.+$")


def escape_value(value: object) -> str:
    """Return a value that is safe between double quotes in a NUT file."""
    text = _CONTROL_CHARACTERS.sub('', str(value or ''))
    return text.replace('\\', '\\\\').replace('"', '\\"')


def quote_word(value: object) -> str:
    """Return one word of a NUT file, quoted only when NUT needs the quotes."""
    text = _CONTROL_CHARACTERS.sub('', str(value or ''))
    return f'"{escape_value(text)}"' if not text or _NEEDS_QUOTES.search(text) else text


def split_words(line: str) -> Tuple[List[str], str]:
    """Split a line as NUT does and return its words and its comment."""
    words: List[str] = []
    word: Optional[str] = None
    quoted = False
    position = 0
    while position < len(line):
        character = line[position]
        if character == '\\' and position + 1 < len(line):
            position += 1
            word = (word or '') + line[position]
        elif character == '"':
            quoted = not quoted
            word = word or ''
        elif quoted:
            word = (word or '') + character
        elif character == '#':
            break
        elif character.isspace():
            if word is not None:
                words.append(word)
                word = None
        else:
            word = (word or '') + character
        position += 1
    if word is not None:
        words.append(word)
    return words, line[position + 1:].strip() if position < len(line) else ''


def normalize_credential(value: object, default: str) -> str:
    """Return a credential, or the default when it is empty."""
    return str(value or '').strip() or default


def normalize_role(value: object, default: str = DEFAULT_ROLE) -> str:
    """Return a role known to NUT, or the default."""
    role = str(value or '').strip().lower()
    return role if role in MONITOR_ROLES else default


def render_monitor_line(ups_name: str, host: str, username: object, password: object, role: object,
                        power_value: int = 1) -> str:
    """Return one complete MONITOR line."""
    return ' '.join((
        'MONITOR',
        quote_word(f'{ups_name}@{host}'),
        str(power_value),
        quote_word(normalize_credential(username, DEFAULT_USERNAME)),
        quote_word(normalize_credential(password, DEFAULT_PASSWORD)),
        normalize_role(role),
    ))


def normalize_monitor_line(line: str, default_username: str = DEFAULT_USERNAME,
                           default_password: str = DEFAULT_PASSWORD) -> str:
    """Complete an old or partial MONITOR line; any other line is returned unchanged."""
    words, comment = split_words(line)
    if len(words) < 2 or words[0].upper() != 'MONITOR':
        return line
    if len(words) == 6 and words[2].isdigit() and words[5].lower() in MONITOR_ROLES:
        return line

    rest = words[2:]
    power_value = int(rest.pop(0)) if rest and rest[0].isdigit() else 1
    role = DEFAULT_ROLE
    if rest and rest[-1].lower() in MONITOR_ROLES:
        role = rest.pop().lower()
    username = normalize_credential(rest[0] if rest else '', default_username)
    password = normalize_credential(rest[1] if len(rest) > 1 else '', default_password)
    ups_name, _, host = words[1].partition('@')
    indent = line[:len(line) - len(line.lstrip())]
    rendered = render_monitor_line(ups_name, host or 'localhost', username, password, role, power_value)
    return f'{indent}{rendered}' + (f'  # {comment}' if comment else '')


def normalize_upsmon_conf(content: str, default_username: str = DEFAULT_USERNAME,
                          default_password: str = DEFAULT_PASSWORD) -> str:
    """Complete every MONITOR line of an upsmon.conf."""
    return ''.join(
        normalize_monitor_line(line.rstrip('\r\n'), default_username, default_password)
        + line[len(line.rstrip('\r\n')):]
        for line in str(content or '').splitlines(keepends=True)
    )


def enforce_notifycmd(content: object) -> str:
    """Make NOTIFYCMD point to the notifier of this installation."""
    from core.events.notifier_path import get_ups_notifier_command_path

    notifycmd = f"NOTIFYCMD {get_ups_notifier_command_path()}"
    text = str(content or '')
    if not text.strip():
        return f'{notifycmd}\n'
    if _NOTIFYCMD.search(text):
        return _NOTIFYCMD.sub(lambda _match: notifycmd, text)
    if _SHUTDOWNCMD.search(text):
        return _SHUTDOWNCMD.sub(lambda match: f'{match.group(0)}\n{notifycmd}', text, count=1)
    return f"{text}{'' if text.endswith(chr(10)) else chr(10)}{notifycmd}\n"
