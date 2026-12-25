"""Extranotifs Package.

Defines package exports and module-level initialization helpers.
"""

from .ntfy import NtfyNotifier, test_notification, send_event_notification
from .routes import create_blueprint
import os
from core.logger import system_logger as logger

# Global model variable (will be set in app.py when db.ModelClasses is available)
NtfyConfig = None

# Try to get the NtfyConfig model from db.ModelClasses
def get_ntfy_model():
    """Get the NtfyConfig model from db.ModelClasses"""
    try:
        from app import db
        global NtfyConfig
        if hasattr(db, 'ModelClasses') and hasattr(db.ModelClasses, 'NtfyConfig'):
            NtfyConfig = db.ModelClasses.NtfyConfig
            logger.info("✅ Ntfy model loaded from central DB registry")
            return True
        else:
            logger.warning("⚠️ NtfyConfig model not available in db.ModelClasses")
            return False
    except Exception as e:
        logger.error(f"Error loading NtfyConfig model: {str(e)}")
        return False

# Export all necessary functions and classes
__all__ = [
    'NtfyNotifier', 'test_notification', 'send_event_notification',
    'create_blueprint', 'NtfyConfig', 'get_ntfy_model'
]
