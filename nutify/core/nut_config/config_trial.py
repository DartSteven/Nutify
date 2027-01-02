"""Try a local NUT configuration in its own folder, leaving the installed one untouched."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterator, List

from core.logger import system_logger as logger
from core.nut.processes import is_running
from core.nut.service_user import get_nut_service_user
from core.nut_config.target_validation import wait_for_upsc_targets
from core.settings import (
    NUT_SERVICE_START_TIMEOUT,
    NUT_START_DRIVER_CMD,
    NUT_START_SERVER_CMD,
    NUT_STOP_DRIVER_CMD,
    NUT_STOP_SERVER_CMD,
    UPS_CONF_PATH,
    UPSC_BIN,
)

_DRIVER_LINE = re.compile(r'(?m)^\s*driver\s*=\s*"?([\w.-]+)')
_COMMAND_TIMEOUT_SECONDS = 60


class TrialError(Exception):
    """A NUT program of the tried configuration did not start."""


def try_configuration(files: Dict[str, str], targets: List[dict]) -> tuple:
    """Start the files in a private folder and return the result of reading every target."""
    with _installed_services_paused(), tempfile.TemporaryDirectory(prefix='nutify-', dir='/tmp') as folder:
        environment = _prepare_folder(Path(folder), files)
        try:
            _start(NUT_START_DRIVER_CMD, 'NUT drivers', environment)
            _start(NUT_START_SERVER_CMD, 'NUT server', environment)
            return wait_for_upsc_targets(targets, UPSC_BIN, timeout_seconds=NUT_SERVICE_START_TIMEOUT)
        finally:
            _run(NUT_STOP_SERVER_CMD, environment)
            _run(NUT_STOP_DRIVER_CMD, environment)


def _prepare_folder(folder: Path, files: Dict[str, str]) -> Dict[str, str]:
    state = folder / 'state'
    state.mkdir(mode=0o700)
    for name, content in files.items():
        path = folder / name
        path.write_text(content, encoding='utf-8')
        path.chmod(0o600)
    if os.geteuid() == 0:
        for path in (folder, *folder.iterdir()):
            shutil.chown(path, get_nut_service_user())
    return {
        **os.environ,
        'NUT_CONFPATH': str(folder),
        'NUT_STATEPATH': str(state),
        'NUT_ALTPIDPATH': str(state),
        'NUT_PIDPATH': str(state),
    }


@contextmanager
def _installed_services_paused() -> Iterator[None]:
    """Free the device and the port, then start again what was running.

    upsmon is left running, so the machine stays protected during the trial.
    """
    try:
        drivers = _DRIVER_LINE.findall(Path(UPS_CONF_PATH).read_text(encoding='utf-8', errors='replace'))
    except OSError:
        drivers = []
    drivers_running = is_running(drivers)
    server_running = is_running(['upsd'])
    if server_running:
        _run(NUT_STOP_SERVER_CMD)
    if drivers_running:
        _run(NUT_STOP_DRIVER_CMD)
    try:
        yield
    finally:
        for was_running, command, name in (
            (drivers_running, NUT_START_DRIVER_CMD, 'drivers'),
            (server_running, NUT_START_SERVER_CMD, 'server'),
        ):
            if was_running and _run(command).returncode != 0:
                logger.error("The installed NUT %s did not start again after the trial", name)


def _start(command: str, name: str, environment: Dict[str, str]) -> None:
    result = _run(command, environment)
    if result.returncode != 0:
        raise TrialError(f"Failed to start {name}: {(result.stderr or result.stdout).strip()}")


def _run(command: str, environment: Dict[str, str] | None = None) -> subprocess.CompletedProcess:
    arguments = shlex.split(command)
    try:
        return subprocess.run(
            arguments, capture_output=True, text=True, timeout=_COMMAND_TIMEOUT_SECONDS, env=environment,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(arguments, 1, '', str(exc))
