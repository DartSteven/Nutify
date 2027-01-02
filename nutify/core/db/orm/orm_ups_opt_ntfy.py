"""
Ntfy Configuration ORM Model.
This module defines the SQLAlchemy ORM model for the ups_opt_ntfy table.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, LargeBinary
import pytz

from core.settings.field_encryption import encrypted_property

# These will be set during initialization
logger = None

class NtfyConfig:
    """Model for Ntfy configuration"""
    __tablename__ = 'ups_opt_ntfy'
    
    id = Column(Integer, primary_key=True)
    target_id = Column(Integer, nullable=True, index=True)
    server_type = Column(String(50), nullable=False, default='ntfy.sh')
    server = Column(String(255), nullable=False, default='https://ntfy.sh')
    _topic = Column('topic', LargeBinary)
    use_auth = Column(Boolean, default=False)
    _username = Column('username', LargeBinary)
    _password = Column('password', LargeBinary)
    priority = Column(Integer, default=3)
    use_tags = Column(Boolean, default=False)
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
    updated_at = Column(DateTime(timezone=True), 
                       default=lambda: datetime.now(pytz.UTC),
                       onupdate=lambda: datetime.now(pytz.UTC))
    
    topic = encrypted_property('_topic', 'topic')
    username = encrypted_property('_username', 'username')
    password = encrypted_property('_password', 'password')

    def to_dict(self):
        """Convert model to dictionary"""
        # Convert UTC timestamps to local timezone for display
        from core.db.ups.utils import utc_to_local
        
        return {
            'id': self.id,
            'target_id': self.target_id,
            'server_type': self.server_type,
            'server': self.server,
            'topic': self.topic,
            'use_auth': self.use_auth,
            'username': self.username,
            'password': '********' if self.password else '',
            'priority': self.priority,
            'use_tags': self.use_tags,
            'render_mode': self.render_mode or 'graphic',
            'is_default': self.is_default,
            'notify_onbatt': self.notify_onbatt,
            'notify_online': self.notify_online,
            'notify_lowbatt': self.notify_lowbatt,
            'notify_commok': self.notify_commok,
            'notify_commbad': self.notify_commbad,
            'notify_shutdown': self.notify_shutdown,
            'notify_replbatt': self.notify_replbatt,
            'notify_nocomm': self.notify_nocomm,
            'notify_noparent': self.notify_noparent,
            'created_at': utc_to_local(self.created_at).isoformat() if self.created_at else None,
            'updated_at': utc_to_local(self.updated_at).isoformat() if self.updated_at else None
        }
    
    def is_event_enabled(self, event_type):
        """Check if notification for event type is enabled"""
        event_map = {
            'ONBATT': self.notify_onbatt,
            'ONLINE': self.notify_online,
            'LOWBATT': self.notify_lowbatt,
            'COMMOK': self.notify_commok,
            'COMMBAD': self.notify_commbad,
            'SHUTDOWN': self.notify_shutdown,
            'REPLBATT': self.notify_replbatt,
            'NOCOMM': self.notify_nocomm,
            'NOPARENT': self.notify_noparent
        }
        return event_map.get(event_type, False)
    
    @classmethod
    def utc_to_local(cls, utc_dt):
        """
        Convert a UTC datetime to the configured local timezone.
        
        Args:
            utc_dt: UTC datetime object
            
        Returns:
            datetime: Local timezone datetime object
        """
        from core.db.ups.utils import utc_to_local as utils_utc_to_local
        return utils_utc_to_local(utc_dt)
    
    @classmethod
    def local_to_utc(cls, local_dt):
        """
        Convert a local timezone datetime to UTC.
        
        Args:
            local_dt: Local timezone datetime object
            
        Returns:
            datetime: UTC datetime object
        """
        from core.db.ups.utils import local_to_utc as utils_local_to_utc
        return utils_local_to_utc(local_dt)

def init_model(model_base, db_logger=None):
    """
    Initialize the NtfyConfig model with the SQLAlchemy base.
    
    Args:
        model_base: SQLAlchemy declarative base class
        db_logger: Logger for database operations
        
    Returns:
        The initialized NtfyConfig model class
    """
    global logger
    
    if db_logger:
        logger = db_logger
    else:
        import logging
        logger = logging.getLogger('database')
        
    class NtfyConfigModel(model_base, NtfyConfig):
        """ORM model for Ntfy configuration"""
        __table_args__ = {'extend_existing': True}
    
    return NtfyConfigModel 
