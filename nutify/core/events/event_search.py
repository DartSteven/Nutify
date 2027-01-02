"""Filtered event list and counters, computed on every stored event."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, Optional

import pytz
from sqlalchemy import func

from core.db.ups import db
from core.multi_nut.target_scope import apply_target_scope
from core.notifications.event_types import normalize_event_code

from .time_utils import serialize_utc_timestamp

MAX_PAGE_SIZE = 200


def _events(target_id: Optional[int]):
    model = db.ModelClasses.UPSEvent
    return model, apply_target_scope(model, model.query, target_id)


def find_events(target_id: Optional[int], *, types: Iterable[str] = (), hours: Optional[int] = None,
                offset: int = 0, limit: int = 50) -> Dict[str, object]:
    """Return one page of events, newest first, and how many match the filters."""
    model, query = _events(target_id)
    codes = [normalize_event_code(code) for code in types]
    if codes:
        query = query.filter(model.event_type.in_(codes))
    if hours:
        query = query.filter(model.timestamp_utc >= datetime.now(timezone.utc) - timedelta(hours=hours))
    rows = (
        query.order_by(model.timestamp_utc.desc(), model.id.desc())
        .offset(max(0, offset)).limit(min(MAX_PAGE_SIZE, max(1, limit))).all()
    )
    return {
        'total': query.count(),
        'rows': [
            {
                'id': row.id,
                'event_type': row.event_type,
                'acknowledged': bool(row.acknowledged),
                'timestamp_utc_begin': serialize_utc_timestamp(row.timestamp_utc_begin or row.timestamp_utc),
                'timestamp_utc_end': serialize_utc_timestamp(row.timestamp_utc_end),
            }
            for row in rows
        ],
    }


def count_events(target_id: Optional[int], timezone_name: str) -> Dict[str, object]:
    """Return the counters of all events; "today" starts at local midnight."""
    model, query = _events(target_id)
    local_now = datetime.now(pytz.timezone(timezone_name))
    midnight = local_now.tzinfo.localize(datetime(local_now.year, local_now.month, local_now.day))
    begin = func.coalesce(model.timestamp_utc_begin, model.timestamp_utc)
    battery_days = query.filter(
        model.event_type == 'ONBATT', model.timestamp_utc_end > begin,
    ).with_entities(func.sum(func.julianday(model.timestamp_utc_end) - func.julianday(begin))).scalar()
    latest = query.order_by(model.timestamp_utc.desc(), model.id.desc()).first()
    return {
        'total': query.count(),
        'today': query.filter(model.timestamp_utc >= midnight.astimezone(timezone.utc)).count(),
        'battery_seconds': round((battery_days or 0) * 86400),
        'last_event_type': latest.event_type if latest is not None else None,
    }
