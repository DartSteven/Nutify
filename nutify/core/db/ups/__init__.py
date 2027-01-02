"""
UPS Database Module Initialization.
This module provides functions and classes for working with UPS data.
"""

from flask_socketio import SocketIO
from flask_sqlalchemy import SQLAlchemy
from core.logger import database_logger as logger

logger.info("💾 Initializing UPS database module")

from core.db import sqlite_pragmas  # noqa: E402,F401  (registers the connection settings)

# Create database instance
db = SQLAlchemy()

# Import core components from submodules
from core.db.ups.utils import UPSData, configure_ups, calculate_realpower, data_lock, ups_lock
from core.db.ups.data import get_ups_data
from core.db.ups.cache import websocket, init_websocket
from core.db.ups.models import (
    STATIC_FIELDS, DYNAMIC_FIELDS
)
from core.db.ups.unified_access import create_static_model, get_ups_model, get_static_model

# Import event handling functions

# Create a SocketIO instance for UPS events
socketio = SocketIO()

# Store for model instances
UPSDynamicData = None
UPSStaticData = None
UPSEvent = None
UPSCommand = None
VariableConfig = None
ReportSchedule = None
UPSVariable = None
MailConfig = None
UPSMonitorTarget = None
UPSMonitorPolicy = None
UPSMonitorData = None
UPSMonitorVariableMapping = None

def register_models_from_modelclasses(model_classes):
    """
    Register all models from ModelClasses in their global variables.
    This is needed if the models weren't available during db_module initialization.
    
    Args:
        model_classes: The ModelClasses namespace from db.ModelClasses
    
    Returns:
        dict: Dictionary with registered models
    """
    global UPSEvent, UPSCommand, VariableConfig, ReportSchedule, UPSVariable, MailConfig, UPSStaticData, UPSDynamicData
    global UPSMonitorTarget, UPSMonitorPolicy, UPSMonitorData, UPSMonitorVariableMapping
    
    if hasattr(model_classes, 'UPSEvent'):
        UPSEvent = model_classes.UPSEvent
        logger.info("✅ UPSEvent model registered")
    
    if hasattr(model_classes, 'UPSCommand'):
        UPSCommand = model_classes.UPSCommand
        logger.info("✅ UPSCommand model registered")
    
    if hasattr(model_classes, 'VariableConfig'):
        VariableConfig = model_classes.VariableConfig
        logger.info("✅ VariableConfig model registered")
    
    if hasattr(model_classes, 'ReportSchedule'):
        ReportSchedule = model_classes.ReportSchedule
        logger.info("✅ ReportSchedule model registered")
    
    if hasattr(model_classes, 'UPSVariable'):
        UPSVariable = model_classes.UPSVariable
        logger.info("✅ UPSVariable model registered")
    
    if hasattr(model_classes, 'MailConfig'):
        MailConfig = model_classes.MailConfig
        logger.info("✅ MailConfig model registered")

    if hasattr(model_classes, 'UPSMonitorTarget'):
        UPSMonitorTarget = model_classes.UPSMonitorTarget
        logger.info("✅ UPSMonitorTarget model registered")

    if hasattr(model_classes, 'UPSMonitorPolicy'):
        UPSMonitorPolicy = model_classes.UPSMonitorPolicy
        logger.info("✅ UPSMonitorPolicy model registered")

    if hasattr(model_classes, 'UPSMonitorData'):
        UPSMonitorData = model_classes.UPSMonitorData
        logger.info("✅ UPSMonitorData model registered")

    if hasattr(model_classes, 'UPSMonitorVariableMapping'):
        UPSMonitorVariableMapping = model_classes.UPSMonitorVariableMapping
        logger.info("✅ UPSMonitorVariableMapping model registered")
    
    if hasattr(model_classes, 'UPSStaticData'):
        UPSStaticData = model_classes.UPSStaticData
        logger.info("✅ UPSStaticData model registered")
    
    if hasattr(model_classes, 'UPSDynamicData'):
        UPSDynamicData = model_classes.UPSDynamicData
        logger.info("✅ UPSDynamicData model registered")
    
    return {
        'UPSEvent': UPSEvent,
        'UPSCommand': UPSCommand,
        'VariableConfig': VariableConfig,
        'ReportSchedule': ReportSchedule,
        'UPSVariable': UPSVariable,
        'MailConfig': MailConfig,
        'UPSStaticData': UPSStaticData,
        'UPSDynamicData': UPSDynamicData,
        'UPSMonitorTarget': UPSMonitorTarget,
        'UPSMonitorPolicy': UPSMonitorPolicy,
        'UPSMonitorData': UPSMonitorData,
        'UPSMonitorVariableMapping': UPSMonitorVariableMapping,
    }


# List of modules exported from this package
__all__ = [
    'db',
    'UPSData',
    'configure_ups',
    'calculate_realpower',
    'get_ups_data',
    'STATIC_FIELDS',
    'DYNAMIC_FIELDS',
    'socketio',
    'websocket',
    'init_websocket',
    'data_lock',
    'ups_lock',
    'UPSDynamicData',
    'UPSStaticData',
    'UPSEvent',
    'UPSCommand',
    'VariableConfig',
    'ReportSchedule',
    'UPSVariable',
    'create_static_model',
    'get_ups_model',
    'get_static_model',
    'register_models_from_modelclasses',
    'MailConfig',
    'UPSMonitorTarget',
    'UPSMonitorPolicy',
    'UPSMonitorData',
    'UPSMonitorVariableMapping',
]
