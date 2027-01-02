"""Conversions of loosely typed values (NUT text, database rows, requests) to numbers."""

import re


def to_float(value, default=None):
    """Return the value as a float, or the default when it is not a number."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def to_float_or_zero(value):
    """Return the value as a float, or 0.0 when it is not a number."""
    return to_float(value, 0.0)


def to_float_or_same(value):
    """Return the value as a float when possible, otherwise unchanged."""
    return to_float(value, value)


def number_in_text(value):
    """Return the number of a reading that may carry a unit, such as ``230.1 V``."""
    if isinstance(value, (int, float)):
        return float(value)
    return to_float(re.sub(r'[^0-9.+-]', '', str(value or '')))
