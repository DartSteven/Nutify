"""
Mail Configuration ORM Model.
This module defines the SQLAlchemy ORM model for the ups_opt_mail_config table.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, LargeBinary
import pytz

from core.settings.field_encryption import encrypted_property

# These will be set during initialization
db = None
logger = None

class MailConfig:
    """Model for email configuration"""
    __tablename__ = 'ups_opt_mail_config'
    
    id = Column(Integer, primary_key=True)
    target_id = Column(Integer, nullable=True, index=True)
    smtp_server = Column(String(255), nullable=False)
    smtp_port = Column(Integer, nullable=False)
    username = Column(String(255))
    _password = Column('password', LargeBinary)
    enabled = Column(Boolean, default=False)
    provider = Column(String(50))  # Email provider
    tls = Column(Boolean, default=True)
    tls_starttls = Column(Boolean, default=True)
    render_mode = Column(String(20), nullable=False, default='graphic')
    is_default = Column(Boolean, default=False)  # Whether this is the default configuration
    to_email = Column(String(255))  # Email address for receiving test emails and notifications
    _from_email = Column('from_email', String(255))  # Email address used as sender (especially for Amazon SES)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(pytz.UTC))
    updated_at = Column(DateTime(timezone=True), 
                      default=lambda: datetime.now(pytz.UTC),
                      onupdate=lambda: datetime.now(pytz.UTC))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        logger.debug("📅 Creating MailConfig")
        logger.debug(f"📅 Created at will use UTC: {datetime.now(pytz.UTC)}")

    password = encrypted_property('_password', 'password')

    @property
    def from_email(self):
        """Returns the explicit from_email if set, otherwise falls back to username"""
        return self._from_email if hasattr(self, '_from_email') and self._from_email else self.username
        
    @from_email.setter
    def from_email(self, value):
        """Sets the from_email field"""
        self._from_email = value
        
    @property
    def from_name(self):
        """Returns the username's local part as the from_name"""
        if self.username and '@' in self.username:
            return self.username.split('@')[0]
        return self.username
        
    @classmethod
    def get_default(cls, target_id=None):
        """Get the default global mail configuration."""
        query = cls.query
        if hasattr(cls, 'target_id'):
            query = query.filter(cls.target_id.is_(None))
        return query.filter_by(is_default=True).first() or query.order_by(cls.id.asc()).first()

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
    Initialize the MailConfig model with the SQLAlchemy base.
    
    Args:
        model_base: SQLAlchemy declarative base class
        db_logger: Logger for database operations
        
    Returns:
        The initialized MailConfig model class
    """
    global db, logger
    db = model_base
    
    if db_logger:
        logger = db_logger
    else:
        import logging
        logger = logging.getLogger('database')
    
    class MailConfigModel(model_base, MailConfig):
        """ORM model for mail configuration"""
        __table_args__ = {'extend_existing': True}
    
    return MailConfigModel 
