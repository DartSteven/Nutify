"""Options of ups.conf that only some NUT drivers accept."""

import re

# Every other driver refuses to start when it finds "pollfreq".
_POLLFREQ_DRIVERS = frozenset({'usbhid-ups', 'snmp-ups', 'nutdrv_qx', 'mge-shut'})
_DRIVER = re.compile(r'^\s*driver\s*=\s*"?([^"\s#]+)', re.MULTILINE)
_POLLFREQ = re.compile(r'^[ \t]*pollfreq[ \t]*=.*(?:\n|\Z)', re.MULTILINE)


def drop_unsupported_pollfreq(ups_conf: str) -> str:
    """Remove "pollfreq" from the sections whose driver does not know it."""
    sections = re.split(r'(?m)^(?=[ \t]*\[)', ups_conf or '')
    for index, section in enumerate(sections):
        driver = _DRIVER.search(section)
        if driver and driver.group(1) not in _POLLFREQ_DRIVERS:
            sections[index] = _POLLFREQ.sub('', section)
    return ''.join(sections)
