"""Browser push subscriptions, one row per user device."""

from __future__ import annotations

from datetime import datetime

import pytz
from sqlalchemy import Column, DateTime, Integer, String, Text


class WebPushSubscription:
    """One browser or installed web app that receives notifications."""

    __tablename__ = 'ups_opt_webpush'

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False, index=True)
    label = Column(String(80), nullable=False)
    endpoint_hash = Column(String(64), nullable=False, unique=True)
    # Endpoint and authentication secret, encrypted as one JSON document.
    credentials = Column(Text, nullable=False)
    p256dh = Column(String(120), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(pytz.UTC), nullable=False)
    last_success_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(String(200), nullable=True)


def init_model(model_base, _logger=None):
    """Initialize WebPushSubscription model with the SQLAlchemy base."""

    class WebPushSubscriptionModel(model_base, WebPushSubscription):
        __table_args__ = ({'extend_existing': True},)

    return WebPushSubscriptionModel
