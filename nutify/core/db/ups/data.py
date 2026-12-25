"""
UPS Data Operations Module.
This module provides functions for retrieving and processing UPS data.
"""

import subprocess

from core.logger import database_logger as logger
from core.db.ups.utils import UPSData, ups_lock, ups_config, calculate_realpower
from core.settings import UPSC_BIN


def get_ups_data():
    """
    Get the current UPS data
    
    Returns:
        UPSData: UPS data object with current readings
        
    Raises:
        UPSDataError: If retrieving UPS data fails
    """
    try:
        # Check connection status first using the connection monitor
        from core.db.internal_checker import is_ups_connected, get_ups_connection_status
        
        if not is_ups_connected():
            # Get connection status for more detailed error
            status = get_ups_connection_status()
            recovery_status = "Initial recovery" if status.get('recovery_attempts', 0) < 5 else "Extended recovery"
            error_msg = f"UPS connection unavailable ({recovery_status})"
            
            # Return a valid UPSData object with error status
            data = UPSData({
                'ups_status': 'NOCOMM',  # Use NOCOMM as standard for no communication
                'battery_charge': 0.0,
                'battery_runtime': 0,
                'input_voltage': 0.0,
                'output_voltage': 0.0,
                'error': error_msg
            })
            logger.warning(f"⚠️ {error_msg}")
            return data
        
        with ups_lock:
            # Ensure configuration is loaded from database if available
            if not ups_config.is_initialized():
                ups_config.load_from_database()
            
            # Always use upsc command directly from settings
            upsc_command = UPSC_BIN
            
            # Check if we have the required parameters
            if not ups_config.name or not ups_config.host:
                msg = f"Missing UPS parameters: name={ups_config.name}, host={ups_config.host}"
                logger.error(msg)
                data = UPSData({
                    'ups_status': 'ERROR',
                    'battery_charge': 0.0,
                    'battery_runtime': 0,
                    'input_voltage': 0.0,
                    'output_voltage': 0.0,
                    'error': msg
                })
                return data
            
            # Construct the UPS target identifier
            ups_target = f"{ups_config.name}@{ups_config.host}"
            logger.debug(f"Running UPS command: {upsc_command} {ups_target}")
            
            try:
                # Run the command
                result = subprocess.run(
                    [upsc_command, ups_target], 
                    capture_output=True, 
                    text=True, 
                    timeout=10
                )
                
                # Check if command failed
                if result.returncode != 0:
                    error_msg = f"UPS command failed: {result.stderr.strip()}"
                    logger.error(error_msg)
                    data = UPSData({
                        'ups_status': 'ERROR',
                        'battery_charge': 0.0,
                        'battery_runtime': 0,
                        'input_voltage': 0.0,
                        'output_voltage': 0.0,
                        'error': error_msg
                    })
                    return data
                
                # Process the command output
                raw_data = {}
                for line in result.stdout.splitlines():
                    if ':' in line:
                        key, value = line.split(':', 1)
                        raw_data[key.strip()] = value.strip()
                
                if not raw_data:
                    logger.warning("No data returned from UPS command")
                    data = UPSData({
                        'ups_status': 'NO_DATA',
                        'battery_charge': 0.0,
                        'battery_runtime': 0,
                        'input_voltage': 0.0,
                        'output_voltage': 0.0,
                        'error': 'No data returned from UPS'
                    })
                    return data
                
                # Calculate real power if needed
                raw_data = calculate_realpower(raw_data)
                
                # Transform NUT format keys to database format (from dot notation to underscore)
                transformed_data = {}
                for key, value in raw_data.items():
                    db_key = key.replace('.', '_')
                    try:
                        float_value = float(value)
                        transformed_data[db_key] = float_value
                    except ValueError:
                        transformed_data[db_key] = value
                
                # Create and return the data object
                data = UPSData(transformed_data)
                return data
                
            except subprocess.TimeoutExpired:
                error_msg = "UPS command timed out after 10 seconds"
                logger.error(error_msg)
                data = UPSData({
                    'ups_status': 'TIMEOUT',
                    'battery_charge': 0.0,
                    'battery_runtime': 0,
                    'input_voltage': 0.0,
                    'output_voltage': 0.0,
                    'error': error_msg
                })
                return data
                
            except Exception as e:
                error_msg = f"Error executing UPS command: {str(e)}"
                logger.error(error_msg)
                data = UPSData({
                    'ups_status': 'ERROR',
                    'battery_charge': 0.0,
                    'battery_runtime': 0,
                    'input_voltage': 0.0,
                    'output_voltage': 0.0,
                    'error': error_msg
                })
                return data
    
    except Exception as e:
        error_msg = f"Error getting UPS data: {str(e)}"
        logger.error(error_msg)
        data = UPSData({
            'ups_status': 'ERROR',
            'battery_charge': 0.0,
            'battery_runtime': 0,
            'input_voltage': 0.0,
            'output_voltage': 0.0,
            'error': error_msg
        })
        return data
