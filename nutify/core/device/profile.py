"""Device facts entered by the user when the UPS cannot report them correctly."""

from __future__ import annotations

from datetime import date
from typing import Dict

from core.settings.feature_store import get_feature, set_feature


_FEATURE = 'device_profile'
_TEXT_LIMITS = {
    'battery_type': 100,
    'device_description': 1000,
    'card_serial': 100,
}
_DATE_FIELDS = ('battery_install_date', 'battery_mfr_date')
PROFILE_FIELDS = (*_TEXT_LIMITS, *_DATE_FIELDS)


def get_device_profile(target_id: int, *, strict: bool = False) -> Dict[str, str]:
    stored = get_feature(_FEATURE, target_id, default={}, strict=strict)
    stored = stored if isinstance(stored, dict) else {}
    return {field: str(stored.get(field) or '') for field in PROFILE_FIELDS}


def set_device_profile(target_id: int, payload: Dict[str, object]) -> Dict[str, str]:
    """Merge the given fields into the profile. An empty value restores the reported one."""
    profile = get_device_profile(target_id, strict=True)
    for field in PROFILE_FIELDS:
        if field not in payload:
            continue
        value = str(payload[field] if payload[field] is not None else '').strip()
        limit = _TEXT_LIMITS.get(field)
        if limit is not None and len(value) > limit:
            raise ValueError(f'{field} must contain at most {limit} characters')
        if limit is None and value:
            try:
                value = date.fromisoformat(value).isoformat()
            except ValueError as exc:
                raise ValueError(f'{field} must be a date in the form YYYY-MM-DD') from exc
        profile[field] = value
    set_feature(_FEATURE, profile, target_id)
    return profile
