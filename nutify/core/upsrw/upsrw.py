"""Upsrw Module.

Implements core runtime logic and helpers used by this feature.
"""

import time
import re
from flask import current_app
from ..db.ups import db, data_lock
from core.logger import ups_logger as logger
from ..socket import notify_variable_update
from core.multi_nut.target_scope import apply_target_scope, resolve_settings_target_id
from core.nut_client import client_error, resolve_endpoint, run_authenticated, run_client
from core.settings import UPSC_BIN, UPSRW_BIN
from core.upsc_readiness import parse_upsc_output

logger.info("🌑 Initializing upsrw")

# Initialize UPSVariable from ModelClasses
UPSVariable = None

def _init_models_if_needed():
    """Initialize UPSVariable model from ModelClasses if needed"""
    global UPSVariable
    if UPSVariable is None:
        # Check if we can get the model from the db.ModelClasses namespace
        if hasattr(db, 'ModelClasses') and hasattr(db.ModelClasses, 'UPSVariable'):
            UPSVariable = db.ModelClasses.UPSVariable
            logger.debug("📚 UPSVariable model initialized from db.ModelClasses")
        else:
            # Fall back to using core.db.models if ModelClasses isn't initialized
            from core.db.models import init_models
            # Use the CACHE_TIMEZONE from the Flask app
            init_models(db, lambda: current_app.CACHE_TIMEZONE)
            
            # Try again to get the model
            if hasattr(db, 'ModelClasses') and hasattr(db.ModelClasses, 'UPSVariable'):
                UPSVariable = db.ModelClasses.UPSVariable
                logger.debug("📚 UPSVariable model initialized after init_models")
            else:
                logger.error("❌ Failed to initialize UPSVariable model")


def _apply_variable_scope(query, target_id=None):
    """Apply target scope when UPSVariable supports target_id."""
    _init_models_if_needed()
    scoped_target_id = resolve_settings_target_id(target_id)
    if UPSVariable is not None and hasattr(UPSVariable, 'target_id'):
        return apply_target_scope(UPSVariable, query, scoped_target_id), scoped_target_id
    return query, scoped_target_id


def _is_valid_variable_name(name):
    """Return True when variable name is compatible with upsrw syntax."""
    candidate = str(name or '').strip()
    return bool(re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', candidate))


def _contains_control_chars(value):
    """Return True when value contains control characters that should be rejected."""
    text_value = str(value)
    return any(ord(char) < 32 for char in text_value)

def parse_variable_list(raw_output):
    """Parse ``upsrw`` output into writable variable dictionaries."""
    variables = []
    current_var = None

    for line in str(raw_output or '').splitlines():
        line = line.strip()
        if not line:
            continue

        # New variable starts with [name]
        if line.startswith('[') and line.endswith(']'):
            current_var = {
                'name': line[1:-1],
                'value': '',
                'description': '',
                'type': '',
                'max_length': '',
                'options': [],
                'ranges': []
            }
            variables.append(current_var)
            continue
        if current_var is None:
            continue

        # Description is the first line after the name
        if not current_var['description']:
            current_var['description'] = line
        elif line.startswith('Type:'):
            current_var['type'] = line.split(':', 1)[1].strip()
        elif line.startswith('Maximum length:'):
            current_var['max_length'] = line.split(':', 1)[1].strip()
        elif line.startswith('Value:'):
            current_var['value'] = line.split(':', 1)[1].strip()
        elif line.startswith('Option:'):
            # Option: "230" SELECTED, or Option: "184-264" for a range
            match = re.fullmatch(r'"(.*)"(\s+SELECTED)?', line.split(':', 1)[1].strip())
            if not match:
                continue
            option, selected = match.groups()
            if current_var['type'].startswith('RANGE'):
                limits = re.fullmatch(r'(-?\d+)-(-?\d+)', option)
                if limits:
                    current_var['ranges'].append({'min': int(limits.group(1)), 'max': int(limits.group(2))})
                continue
            current_var['options'].append(option)
            if selected:
                current_var['value'] = option

    return variables


def get_ups_variables(target_id=None):
    """
    Get the list of available UPS variables
    Args:
        target_id (int, optional): Monitored target. Defaults to the primary UPS.
    Returns: list of dictionaries with name, value, description and allowed values
    """
    try:
        endpoint = resolve_endpoint(target_id)
        result = run_client([UPSRW_BIN, endpoint.spec])
        if result.returncode != 0:
            logger.error(f"Error in the execution of upsrw: {client_error(result)}")
            return []

        variables = parse_variable_list(result.stdout)
        # upsrw does not print the current value of ranges and unlisted options
        missing_values = [var for var in variables if not var['value'] and (var['ranges'] or var['options'])]
        if missing_values:
            current_values = parse_upsc_output(run_client([UPSC_BIN, endpoint.spec]).stdout)
            for var in missing_values:
                var['value'] = current_values.get(var['name'], '')
        logger.info(f"Found {len(variables)} UPS variables for {endpoint.spec}")
        return variables

    except Exception as e:
        logger.error(f"Error in the recovery of UPS variables: {str(e)}")
        return []

def _allowed_values_error(variable, value):
    """Return an error when the UPS restricts the variable and the value is not allowed."""
    if variable['options'] and value not in variable['options']:
        return f"Invalid value. Allowed values: {', '.join(variable['options'])}"
    if variable['ranges']:
        try:
            number = float(value)
        except ValueError:
            number = None
        if number is None or not any(item['min'] <= number <= item['max'] for item in variable['ranges']):
            allowed = ', '.join(f"{item['min']} to {item['max']}" for item in variable['ranges'])
            return f"Invalid value. Allowed range: {allowed}"
    return None


def set_ups_variable(name, value, target_id=None):
    """
    Set the value of a UPS variable
    Parameters:
        name: name of the variable
        value: new value
    Returns: (success, message)
    """
    try:
        if not _is_valid_variable_name(name):
            return False, "Invalid variable name"
        if _contains_control_chars(value):
            return False, "Invalid variable value"

        safe_name = str(name).strip()
        safe_value = str(value)

        # First read the current value
        current = next(
            (var for var in get_ups_variables(target_id) if var['name'] == safe_name),
            None,
        )
        if current is None:
            return False, f"Variable {safe_name} not found"
        old_value = current['value']
        value_error = _allowed_values_error(current, safe_value)
        if value_error:
            return False, value_error

        endpoint = resolve_endpoint(target_id)
        result = run_authenticated(
            UPSRW_BIN,
            ['-s', f"{safe_name}={safe_value}", endpoint.spec],
            endpoint,
        )

        # upsrw exits with status 0 when upsd accepts the write; do not
        # depend on the exact text it prints
        if result.returncode == 0:
            logger.info(f"Command executed successfully for {safe_name}={safe_value}")
            
            # Ensure UPSVariable model is initialized
            _init_models_if_needed()
            
            # Register the modification in the database
            with data_lock:
                modification = UPSVariable(
                    name=safe_name,
                    old_value=old_value,
                    new_value=safe_value,
                    success=True
                )
                if hasattr(modification, 'target_id'):
                    modification.target_id = resolve_settings_target_id(target_id)
                db.session.add(modification)
                db.session.commit()
            
            # Notify via websocket
            notify_variable_update({
                'name': safe_name,
                'value': safe_value,
                'success': True,
                'target_id': resolve_settings_target_id(target_id),
            })
            
            # Wait for the UPS to update the value (up to 3 attempts)
            max_attempts = 3
            for attempt in range(max_attempts):
                time.sleep(1)  # Wait 1 second between attempts
                
                new_variables = get_ups_variables(target_id)
                for var in new_variables:
                    if var['name'] == safe_name and var['value'] == safe_value:
                        logger.info(f"Value updated correctly after {attempt + 1} attempts")
                        return True, "Variable updated successfully"
                
                logger.debug(f"Attempt {attempt + 1}: value not yet updated")
            
            logger.warning(f"The value was not updated after {max_attempts} attempts")
            return True, "Command sent successfully, but the value may take time to update"
            
        error = client_error(result)
        logger.error(f"Error in the execution of upsrw: {error}")
        return False, f"Error: {error}"

    except Exception as e:
        logger.error(f"Error setting variable {safe_name if 'safe_name' in locals() else name}: {str(e)}")
        return False, str(e)

def get_variable_history(variable_name=None, target_id=None):
    """Get the history of variable changes
    
    Args:
        variable_name (str, optional): Name of the variable to filter. If None, returns all variables.
    
    Returns:
        list: List of dictionaries with the history of changes
    """
    try:
        # Ensure UPSVariable model is initialized
        _init_models_if_needed()
        
        with data_lock:
            scoped_query, _ = _apply_variable_scope(UPSVariable.query, target_id)
            query = scoped_query
            
            # Filter by variable name if provided
            if variable_name:
                query = query.filter(UPSVariable.name == variable_name)
                
            history = query.order_by(
                UPSVariable.timestamp_utc.desc()
            ).limit(100).all()
            
            return [{
                'name': h.name,
                'old_value': h.old_value,
                'new_value': h.new_value,
                'timestamp': h.timestamp_utc.isoformat(),
                'success': h.success,
                'target_id': getattr(h, 'target_id', None),
            } for h in history]
            
    except Exception as e:
        logger.error(f"Error retrieving history: {str(e)}")
        return []

def clear_variable_history(target_id=None):
    """Clear the history of changes"""
    try:
        # Ensure UPSVariable model is initialized
        _init_models_if_needed()
        
        with data_lock:
            scoped_query, _ = _apply_variable_scope(UPSVariable.query, target_id)
            scoped_query.delete(synchronize_session=False)
            db.session.commit()
        return True
    except Exception as e:
        logger.error(f"Error clearing history: {str(e)}")
        return False 
