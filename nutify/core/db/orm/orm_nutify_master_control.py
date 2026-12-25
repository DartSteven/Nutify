"""
Nutify Master Control ORM model.
Stores instance-level metadata only (server name and workspace profile).
"""

from datetime import datetime
from typing import Dict, Optional

import pytz
from sqlalchemy import Boolean, Column, DateTime, Integer, String

logger = None
_MODEL_CACHE: Dict[int, type] = {}

PROFILE_SINGLE = "single"
PROFILE_MULTI = "multi"
VALID_MONITORING_PROFILES = {PROFILE_SINGLE, PROFILE_MULTI}


def normalize_monitoring_profile(value: Optional[str]) -> str:
    """Normalize monitoring profile to supported values."""
    normalized = str(value or "").strip().lower()
    if normalized in VALID_MONITORING_PROFILES:
        return normalized
    return PROFILE_SINGLE


class NutifyMasterControl:
    """ORM model for instance-level Nutify metadata."""

    __tablename__ = "nutify_master_control"

    id = Column(Integer, primary_key=True)
    server_name = Column(String(100), nullable=False, default="Nutify")
    monitoring_profile = Column(String(20), nullable=False, default=PROFILE_SINGLE)
    is_configured = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(pytz.UTC))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(pytz.UTC),
        onupdate=lambda: datetime.now(pytz.UTC),
    )

    @classmethod
    def get_current_config(cls) -> Optional["NutifyMasterControl"]:
        """Return configured row first, then latest row."""
        configured = (
            cls.query.filter_by(is_configured=True)
            .order_by(cls.updated_at.desc(), cls.id.desc())
            .first()
        )
        if configured:
            return configured

        return cls.query.order_by(cls.updated_at.desc(), cls.id.desc()).first()

    @classmethod
    def get_server_name(cls) -> str:
        """Return server name from DB with strict behavior."""
        config = cls.get_current_config()
        if config and str(config.server_name or "").strip():
            return str(config.server_name).strip()
        raise Exception("No server_name found in nutify_master_control")

    @classmethod
    def get_monitoring_profile(cls) -> str:
        """Return normalized workspace profile."""
        config = cls.get_current_config()
        if not config:
            return PROFILE_SINGLE
        return normalize_monitoring_profile(getattr(config, "monitoring_profile", None))

def init_model(model_base, db_logger=None):
    """Initialize ORM class bound to provided SQLAlchemy base."""
    global logger
    logger = db_logger

    cache_key = id(model_base)
    if cache_key in _MODEL_CACHE:
        return _MODEL_CACHE[cache_key]

    class NutifyMasterControlModel(model_base, NutifyMasterControl):
        """Bound ORM model for nutify_master_control."""

        __table_args__ = {"extend_existing": True}

    _MODEL_CACHE[cache_key] = NutifyMasterControlModel
    return NutifyMasterControlModel

