"""Bring the local NUT driver and server back after a lost UPS.

upsmon is never stopped here: it is the program that shuts the machine down, so the
protection has to stay active while the other programs are restarted.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Dict, Optional

from core.db.nut_parser import get_nut_mode
from core.logger import system_logger as logger
from core.nut.processes import is_running
from core.nut_config.monitor_lines import split_words
from core.settings import (
    NUT_SCANNER_CMD,
    NUT_START_DRIVER_CMD,
    NUT_START_MONITOR_CMD,
    NUT_START_SERVER_CMD,
    NUT_STOP_DRIVER_CMD,
    UPS_CONF_PATH,
)

_LOCAL_HOSTS = {'', 'localhost', '127.0.0.1', '::1', '[::1]'}
_LOCAL_MODES = {'standalone', 'netserver'}
_DRIVER_ERRORS = ('driver not connected', 'data stale')
_SERVER_ERRORS = ('connection failure', 'connection refused')
_LSUSB_DEVICE = re.compile(r'^Bus (\d+) Device (\d+): ID ([0-9a-f]{4}):([0-9a-f]{4})', re.IGNORECASE | re.MULTILINE)
_COMMAND_TIMEOUT_SECONDS = 45


def read_driver_settings(ups_name: str) -> Dict[str, str]:
    """Return the ups.conf settings of one UPS, or nothing when it has no section."""
    settings: Dict[str, str] = {}
    section = None
    try:
        lines = Path(UPS_CONF_PATH).read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return settings
    for line in lines:
        header = re.match(r'\s*\[([^\]]+)\]', line)
        if header:
            section = header.group(1).strip()
        elif section == ups_name and '=' in line:
            words, _comment = split_words(line.replace('=', ' ', 1))
            if len(words) > 1:
                settings[words[0].lower()] = ' '.join(words[1:])
    return settings


def manages_ups(host: str) -> bool:
    """Return whether this machine runs the NUT server of the UPS."""
    name = str(host or '').strip().lower()
    return name in _LOCAL_HOSTS and get_nut_mode() in _LOCAL_MODES


def recover(ups_name: str, error_message: str) -> bool:
    """Restart what the error points to and return whether something was restarted."""
    message = str(error_message or '').lower()
    acted = False
    if any(text in message for text in _DRIVER_ERRORS):
        acted = _restart_driver(ups_name)
    elif any(text in message for text in _SERVER_ERRORS) and not is_running(['upsd']):
        acted = run_nut_command(NUT_START_SERVER_CMD, 'start the NUT server')
    if not is_running(['upsmon']):
        logger.warning("upsmon is not running: starting it to restore the shutdown protection")
        acted = run_nut_command(NUT_START_MONITOR_CMD, 'start upsmon') or acted
    return acted


def _restart_driver(ups_name: str) -> bool:
    settings = read_driver_settings(ups_name)
    if not settings.get('driver'):
        logger.warning("No driver is configured for %s in ups.conf", ups_name)
        return False
    if settings.get('port', '').lower() == 'auto' and not _usb_device_present(settings):
        logger.info("The USB device of %s is not connected yet", ups_name)
        return False
    run_nut_command(NUT_STOP_DRIVER_CMD, 'stop the NUT drivers')
    return run_nut_command(NUT_START_DRIVER_CMD, 'start the NUT drivers')


def _usb_device_present(settings: Dict[str, str]) -> bool:
    vendor = settings.get('vendorid', '').lower()
    product = settings.get('productid', '').lower()
    listing = _output(['lsusb']) if vendor else None
    if listing is not None:
        for bus, device, found_vendor, found_product in _LSUSB_DEVICE.findall(listing):
            if found_vendor.lower() == vendor and product in ('', found_product.lower()):
                _allow_device_access(bus, device)
                return True
        return False
    scan = _output([NUT_SCANNER_CMD, '--usb_scan'])
    return scan is not None and 'driver =' in scan


def _allow_device_access(bus: str, device: str) -> None:
    """Let the unprivileged driver open a device that was just plugged in again."""
    try:
        Path('/dev/bus/usb', bus, device).chmod(0o666)
    except OSError as exc:
        logger.debug("USB device permissions were not changed: %s", exc)


def _output(command: list) -> Optional[str]:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.debug("%s is not usable: %s", command[0], exc)
        return None
    return result.stdout if result.returncode == 0 else None


def run_nut_command(command: str, purpose: str) -> bool:
    """Run one NUT command and return whether it succeeded."""
    try:
        result = subprocess.run(
            command.split(), capture_output=True, text=True, timeout=_COMMAND_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.error("Could not %s: %s", purpose, exc)
        return False
    if result.returncode != 0:
        logger.warning("Could not %s: %s", purpose, (result.stderr or result.stdout).strip())
        return False
    logger.info("NUT recovery: %s done", purpose)
    return True
