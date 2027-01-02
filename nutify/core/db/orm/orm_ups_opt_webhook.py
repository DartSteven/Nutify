"""
Webhook Configuration ORM Model.
This module defines the SQLAlchemy ORM model for the ups_opt_webhook table.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, LargeBinary, Text
import pytz

from core.settings.field_encryption import encrypted_property

# These will be set during initialization
logger = None

class WebhookConfig:
    """Model for Webhook configuration"""
    __tablename__ = 'ups_opt_webhook'
    
    id = Column(Integer, primary_key=True)
    target_id = Column(Integer, nullable=True, index=True)
    display_name = Column(String(50), nullable=False)
    _url = Column('url', LargeBinary, nullable=False)
    server_type = Column(String(20), default='custom', nullable=False)
    request_method = Column(String(10), default='POST', nullable=False)
    content_type = Column(String(50), default='application/json', nullable=False)
    auth_type = Column(String(20), default='none', nullable=False)
    _auth_username = Column('auth_username', LargeBinary)
    _auth_password = Column('auth_password', LargeBinary)
    _auth_token = Column('auth_token', LargeBinary)
    custom_headers = Column(Text)
    custom_payload = Column(Text)
    custom_params = Column(Text)
    render_mode = Column(String(20), nullable=False, default='graphic')
    include_ups_data = Column(Boolean, default=True)
    verify_ssl = Column(Boolean, default=True)
    is_default = Column(Boolean, default=False)
    
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(pytz.UTC))
    updated_at = Column(DateTime(timezone=True), 
                      default=lambda: datetime.now(pytz.UTC),
                      onupdate=lambda: datetime.now(pytz.UTC))
    
    url = encrypted_property('_url', 'url')
    auth_username = encrypted_property('_auth_username', 'auth username')
    auth_password = encrypted_property('_auth_password', 'auth password')
    auth_token = encrypted_property('_auth_token', 'auth token')

    def to_dict(self):
        """Convert model to dictionary"""
        # Convert UTC timestamps to local timezone for display
        from core.db.ups.utils import utc_to_local
        
        # Truncate URL for display if too long
        url = self.url
        url_display = url
        if url and len(url) > 40:
            url_display = url[:37] + '...'
        
        return {
            'id': self.id,
            'target_id': self.target_id,
            'name': self.display_name,  # Add 'name' field mapped to display_name for frontend compatibility
            'display_name': self.display_name,
            'url': url,
            'url_display': url_display,
            'server_type': self.server_type,
            'request_method': self.request_method,
            'content_type': self.content_type,
            'auth_type': self.auth_type,
            'auth_username': self.auth_username,
            'auth_password': '********' if self.auth_password else '',
            'auth_token': '********' if self.auth_token else '',
            'custom_headers': self.custom_headers,
            'custom_payload': self.custom_payload,
            'custom_params': self.custom_params,
            'render_mode': self.render_mode or 'graphic',
            'include_ups_data': self.include_ups_data,
            'verify_ssl': self.verify_ssl,
            'is_default': self.is_default,
            'created_at': utc_to_local(self.created_at).isoformat() if self.created_at else None,
            'updated_at': utc_to_local(self.updated_at).isoformat() if self.updated_at else None
        }
    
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
    Initialize the WebhookConfig model with the SQLAlchemy base.
    
    Args:
        model_base: SQLAlchemy declarative base class
        db_logger: Logger for database operations
        
    Returns:
        The initialized WebhookConfig model class
    """
    global logger
    
    if db_logger:
        logger = db_logger
    else:
        import logging
        logger = logging.getLogger('database')
        
    class WebhookConfigModel(model_base, WebhookConfig):
        """ORM model for Webhook configuration"""
        __table_args__ = {'extend_existing': True}
    
    return WebhookConfigModel 
