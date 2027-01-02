"""
Telegram Configuration ORM Model.
This module defines the SQLAlchemy ORM model for the ups_opt_telegram table.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, LargeBinary
import pytz

from core.settings.field_encryption import encrypted_property

# These will be set during initialization
logger = None


class TelegramConfig:
    """Model for Telegram configuration."""

    __tablename__ = 'ups_opt_telegram'

    id = Column(Integer, primary_key=True)
    target_id = Column(Integer, nullable=True, index=True)
    display_name = Column(String(80), nullable=False, default='Telegram')
    _bot_token = Column('bot_token', LargeBinary, nullable=False)
    _chat_id = Column('chat_id', LargeBinary, nullable=False)
    parse_mode = Column(String(20), nullable=False, default='HTML')
    disable_web_preview = Column(Boolean, default=False)
    render_mode = Column(String(20), nullable=False, default='graphic')
    is_default = Column(Boolean, default=False)

    # Event notification settings
    notify_onbatt = Column(Boolean, default=False)
    notify_online = Column(Boolean, default=False)
    notify_lowbatt = Column(Boolean, default=False)
    notify_commok = Column(Boolean, default=False)
    notify_commbad = Column(Boolean, default=False)
    notify_shutdown = Column(Boolean, default=False)
    notify_replbatt = Column(Boolean, default=False)
    notify_nocomm = Column(Boolean, default=False)
    notify_noparent = Column(Boolean, default=False)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(pytz.UTC))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(pytz.UTC),
        onupdate=lambda: datetime.now(pytz.UTC),
    )

    bot_token = encrypted_property('_bot_token', 'bot token')
    chat_id = encrypted_property('_chat_id', 'chat id')

    def is_event_enabled(self, event_type):
        """Return whether event notifications are enabled for this config."""
        event = str(event_type or '').strip().upper()
        if event == 'FSD':
            event = 'SHUTDOWN'
        event_map = {
            'ONBATT': self.notify_onbatt,
            'ONLINE': self.notify_online,
            'LOWBATT': self.notify_lowbatt,
            'COMMOK': self.notify_commok,
            'COMMBAD': self.notify_commbad,
            'SHUTDOWN': self.notify_shutdown,
            'REPLBATT': self.notify_replbatt,
            'NOCOMM': self.notify_nocomm,
            'NOPARENT': self.notify_noparent,
        }
        return bool(event_map.get(event, False))

    def to_dict(self):
        """Convert model to dictionary."""
        from core.db.ups.utils import utc_to_local

        return {
            'id': self.id,
            'target_id': self.target_id,
            'name': self.display_name,
            'display_name': self.display_name,
            'bot_token': '********' if self.bot_token else '',
            'chat_id': '********' if self.chat_id else '',
            'parse_mode': self.parse_mode,
            'disable_web_preview': bool(self.disable_web_preview),
            'render_mode': self.render_mode or 'graphic',
            'is_default': bool(self.is_default),
            'notify_onbatt': bool(self.notify_onbatt),
            'notify_online': bool(self.notify_online),
            'notify_lowbatt': bool(self.notify_lowbatt),
            'notify_commok': bool(self.notify_commok),
            'notify_commbad': bool(self.notify_commbad),
            'notify_shutdown': bool(self.notify_shutdown),
            'notify_replbatt': bool(self.notify_replbatt),
            'notify_nocomm': bool(self.notify_nocomm),
            'notify_noparent': bool(self.notify_noparent),
            'created_at': utc_to_local(self.created_at).isoformat() if self.created_at else None,
            'updated_at': utc_to_local(self.updated_at).isoformat() if self.updated_at else None,
        }


def init_model(model_base, db_logger=None):
    """
    Initialize the TelegramConfig model with the SQLAlchemy base.

    Args:
        model_base: SQLAlchemy declarative base class
        db_logger: Logger for database operations

    Returns:
        The initialized TelegramConfig model class
    """
    global logger

    if db_logger:
        logger = db_logger
    else:
        import logging
        logger = logging.getLogger('database')

    class TelegramConfigModel(model_base, TelegramConfig):
        __table_args__ = {'extend_existing': True}

    return TelegramConfigModel
