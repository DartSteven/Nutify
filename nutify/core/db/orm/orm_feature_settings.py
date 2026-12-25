"""Generic storage for optional feature settings.

Existing tables are recreated when a column is added, so features that only
need a few values keep them here instead of changing established schemas.
"""

from __future__ import annotations

from datetime import datetime

import pytz
from sqlalchemy import Column, DateTime, Integer, String, Text, UniqueConstraint


class FeatureSetting:
    """One JSON document per feature and scope (instance or target)."""

    __tablename__ = 'nutify_feature_settings'

    id = Column(Integer, primary_key=True)
    scope = Column(String(32), nullable=False, index=True)
    name = Column(String(64), nullable=False)
    value = Column(Text, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(pytz.UTC),
        onupdate=lambda: datetime.now(pytz.UTC),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint('scope', 'name', name='uq_feature_settings_scope_name'),
    )


def init_model(model_base, _logger=None):
    """Initialize FeatureSetting model with the SQLAlchemy base."""

    class FeatureSettingModel(model_base, FeatureSetting):
        __table_args__ = FeatureSetting.__table_args__ + ({'extend_existing': True},)

    return FeatureSettingModel
