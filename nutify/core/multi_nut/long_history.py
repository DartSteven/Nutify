"""Hourly history read straight from the stored snapshots, for long periods."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List

import pytz
from sqlalchemy import Float, func

from core.db.ups import db

from .storage_core import models, utc_now


def _window(Data, target_id: int, hours: int):
    return Data.target_id == int(target_id), Data.timestamp_utc >= utc_now() - timedelta(hours=hours)


def load_hourly_history(target_id: int, hours: int) -> List[Dict[str, object]]:
    """Return one row per hour with the average of every numeric metric.

    ``sample_count`` counts all snapshots of the hour and ``measured_count``
    only those that carry a power or load reading.
    """
    _, _, Data = models()
    metrics = [column.name for column in Data.__table__.columns if isinstance(column.type, Float)]
    hour = func.strftime('%Y-%m-%d %H:00:00', Data.timestamp_utc)
    rows = db.session.query(
        hour.label('hour'),
        func.count(Data.id).label('sample_count'),
        func.count(func.coalesce(Data.ups_realpower, Data.ups_load, Data.ups_power)).label('measured_count'),
        *(func.avg(getattr(Data, name)).label(name) for name in metrics),
    ).filter(*_window(Data, target_id, hours)).group_by(hour).order_by(hour).all()

    history = []
    for row in rows:
        entry = dict(row._mapping)
        start = datetime.strptime(entry.pop('hour'), '%Y-%m-%d %H:%M:%S')
        entry['timestamp_utc'] = pytz.UTC.localize(start).isoformat()
        history.append(entry)
    return history


def load_status_changes(target_id: int, hours: int) -> List[Dict[str, object]]:
    """Return the snapshots at which the reported status changed, oldest first."""
    _, _, Data = models()
    previous = func.lag(Data.ups_status).over(order_by=Data.timestamp_utc)
    statuses = db.session.query(
        Data.timestamp_utc.label('timestamp_utc'),
        Data.ups_status.label('ups_status'),
        previous.label('previous_status'),
    ).filter(*_window(Data, target_id, hours), Data.ups_status.isnot(None)).subquery()
    rows = db.session.query(statuses.c.timestamp_utc, statuses.c.ups_status).filter(
        statuses.c.previous_status.is_distinct_from(statuses.c.ups_status)
    ).order_by(statuses.c.timestamp_utc).all()
    return [
        {'timestamp_utc': row.timestamp_utc.isoformat(), 'ups_status': row.ups_status}
        for row in rows
    ]
