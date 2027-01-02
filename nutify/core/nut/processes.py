"""Look for running NUT programs."""

import os
import subprocess
from typing import Iterable


def is_running(names: Iterable[str]) -> bool:
    """Return whether a program with one of these names is running on this machine."""
    wanted = {os.path.basename(name) for name in names if name}
    try:
        listing = subprocess.run(['ps', '-A', '-o', 'args='], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return any(
        os.path.basename(line.split(None, 1)[0].rstrip(':')) in wanted
        for line in listing.stdout.splitlines()
        if line.strip()
    )
