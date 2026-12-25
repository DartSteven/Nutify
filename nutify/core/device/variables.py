"""Latest NUT variables of a target, exactly as the driver reported them."""

from __future__ import annotations

import json
from typing import Dict, Tuple

from core.db.ups import db
from core.multi_nut.live_variables import get_live_variables
from core.multi_nut.storage_core import models


# Failed polls store a short error document in the same column.
_LOOKBACK_ROWS = 50


def latest_variables(target_id: int) -> Tuple[Dict[str, str], bool]:
    """Return the last known variables and whether the target currently answers."""
    live = get_live_variables(target_id)
    if live is not None:
        variables, reachable = live
        return {str(key): str(value).strip() for key, value in variables.items()}, reachable

    _, _, Data = models()
    rows = (
        db.session.query(Data.raw_json)
        .filter(Data.target_id == int(target_id), Data.raw_json.isnot(None))
        .order_by(Data.timestamp_utc.desc())
        .limit(_LOOKBACK_ROWS)
    )
    online = True
    for index, (raw,) in enumerate(rows):
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(payload, dict) or not payload:
            continue
        if 'poll_error' in payload:
            online = online and index != 0
            continue
        return {str(key): str(value).strip() for key, value in payload.items()}, online
    return {}, False
