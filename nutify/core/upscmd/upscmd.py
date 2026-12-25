"""Upscmd Module.

Implements core runtime logic and helpers used by this feature.
"""

import re
from ..db.ups import db, data_lock
from flask import current_app
from core.settings import (
    UPSCMD_BIN,
    UPSC_BIN
)
import time
from ..socket import notify_command_executed
from core.logger import ups_logger as logger
from core.multi_nut.target_scope import apply_target_scope, resolve_settings_target_id
from core.nut_client import client_error, resolve_endpoint, run_authenticated, run_client
from core.upsc_readiness import parse_upsc_output
from .battery_test import BatteryTestTracker

BATTERY_TEST_MAX_POLLS = 30
BATTERY_TEST_POLL_SECONDS = 2
BATTERY_TEST_KEYS = (
    'ups.status',
    'ups.test.result',
    'battery.charge',
    'battery.voltage',
    'battery.runtime',
)


class CommandValidationError(ValueError):
    """Raised when a command request is rejected before reaching the UPS."""


logger.info("🌍 Initializing upscmd")

# Initialize UPSCommand from ModelClasses
UPSCommand = None

def _init_models_if_needed():
    """Initialize UPSCommand model from ModelClasses if needed"""
    global UPSCommand
    if UPSCommand is None:
        # Check if we can get the model from the db.ModelClasses namespace
        if hasattr(db, 'ModelClasses') and hasattr(db.ModelClasses, 'UPSCommand'):
            UPSCommand = db.ModelClasses.UPSCommand
            logger.debug("📚 UPSCommand model initialized from db.ModelClasses")
        else:
            # Fall back to using core.db.models if ModelClasses isn't initialized
            from core.db.models import init_models
            # Use the CACHE_TIMEZONE from current_app
            init_models(db, lambda: current_app.CACHE_TIMEZONE)
            
            # Try again to get the model
            if hasattr(db, 'ModelClasses') and hasattr(db.ModelClasses, 'UPSCommand'):
                UPSCommand = db.ModelClasses.UPSCommand
                logger.debug("📚 UPSCommand model initialized after init_models")
            else:
                logger.error("❌ Failed to initialize UPSCommand model")


def _apply_command_scope(query, target_id=None):
    """Apply target scope when UPSCommand supports target_id."""
    _init_models_if_needed()
    scoped_target_id = resolve_settings_target_id(target_id)
    if UPSCommand is not None and hasattr(UPSCommand, 'target_id'):
        return apply_target_scope(UPSCommand, query, scoped_target_id), scoped_target_id
    return query, scoped_target_id

def _is_valid_command_name(command):
    """Return True when the name is compatible with upscmd syntax."""
    return bool(re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,127}', str(command or '')))


def parse_command_list(raw_output):
    """Parse ``upscmd -l`` output into command dictionaries."""
    commands = []
    parsing_commands = False
    for line in str(raw_output or '').splitlines():
        # Commands follow the line "Instant commands supported on UPS [ups]:"
        if "Instant commands supported on UPS" in line:
            parsing_commands = True
            continue
        if not parsing_commands or not line.strip():
            continue
        name, separator, description = line.partition(' - ')
        commands.append({
            'name': name.strip(),
            'description': description.strip() if separator else name.strip(),
            'type': 'command'
        })
    return commands


def get_ups_commands(target_id=None):
    """
    Retrieve the list of available commands for the UPS
    Args:
        target_id (int, optional): Monitored target. Defaults to the primary UPS.
    Returns:
        list: List of available commands
    """
    try:
        endpoint = resolve_endpoint(target_id)
        result = run_client([UPSCMD_BIN, '-l', endpoint.spec])
        if result.returncode != 0:
            logger.error(f"Error listing commands for {endpoint.spec}: {client_error(result)}")
            return []

        commands = parse_command_list(result.stdout)
        logger.info(f"Found {len(commands)} commands for {endpoint.spec}")
        return commands

    except Exception as e:
        logger.error(f"Error retrieving UPS commands: {str(e)}", exc_info=True)
        raise


def _monitor_battery_test(ups_target, baseline, current_status):
    """Follow a battery test that was just started and return its output lines."""
    output = ["\nBattery test monitoring:"]
    tracker = BatteryTestTracker(baseline)
    tracker.is_finished(current_status)
    previous = baseline

    for _ in range(BATTERY_TEST_MAX_POLLS):
        for key in BATTERY_TEST_KEYS:
            if key in current_status and previous.get(key) != current_status[key]:
                output.append(f"{key}: {current_status[key]}")
        previous = {**previous, **current_status}

        time.sleep(BATTERY_TEST_POLL_SECONDS)
        current_status = get_ups_status(ups_target)
        if tracker.is_finished(current_status):
            output.append(f"ups.test.result: {current_status['ups.test.result']}")
            return output

    output.append("Monitoring ended before a new test result was reported. Check ups.test.result later.")
    return output


def execute_command(command, target_id=None, extra=None):
    """
    Execute a command on the UPS and monitor the result
    Args:
        command (str): Command to execute
        target_id (int, optional): Monitored target. Defaults to the primary UPS.
        extra (str, optional): Numeric argument, such as a delay in seconds
    Returns:
        tuple: (success, output)
    """
    if not _is_valid_command_name(command):
        raise CommandValidationError("Invalid command name")
    argument = str(extra).strip() if extra is not None else ''
    if argument and not re.fullmatch(r'[0-9]{1,6}', argument):
        raise CommandValidationError("The command argument must be a whole number of seconds")
    command_label = f"{command} {argument}" if argument else command

    try:
        endpoint = resolve_endpoint(target_id)
        ups_target = endpoint.spec
        supported = {item['name'] for item in get_ups_commands(target_id)}
        if command not in supported:
            raise CommandValidationError(f"Command {command} is not supported by {ups_target}")

        logger.info(f"Execution of the command: {command_label} on {ups_target}")
        starts_battery_test = command.startswith('test.battery.start')
        baseline = get_ups_status(ups_target) if starts_battery_test else {}
        arguments = [ups_target, command] + ([argument] if argument else [])
        result = run_authenticated(UPSCMD_BIN, arguments, endpoint)
        success = result.returncode == 0
        
        output = []
        if success and result.stdout.strip():
            output.append(f"Output command: {result.stdout.strip()}")
        if not success:
            output.append(f"Errors: {client_error(result)}")
            
        # Wait a moment to allow the UPS to update its status
        time.sleep(1)
        
        # Read the new status after the command
        current_status = get_ups_status(ups_target)
        
        # Output management based on the type of command
        if command.startswith('beeper.'):
            # For the beeper commands
            output.append("\nBeeper status:")
            if 'ups.beeper.status' in current_status:
                output.append(f"ups.beeper.status: {current_status['ups.beeper.status']}")
            else:
                output.append("The device does not support reading the beeper status")
                output.append("Check manually if the command has had an effect")
                
        elif command.startswith('test.panel.'):
            # Test of the LED/display panel
            output.append("\nTest of the LED/display panel:")
            if 'ups.test.result' in current_status:
                test_result = current_status['ups.test.result']
                output.append(f"ups.test.result: {test_result}")
                
                # Interpret the result correctly
                if test_result == 'No test initiated':
                    output.append("Test panel started")
                    output.append("Check visually that all LEDs/displays turn on correctly")
                    output.append("The test will automatically end after a few seconds")
                elif 'Done' in test_result:
                    output.append("Test panel completed")
                elif 'In progress' in test_result:
                    output.append("Test panel in progress...")
                    output.append("Check visually that all LEDs/displays turn on correctly")
            else:
                output.append("Test panel in progress...")
                output.append("Check visually that all LEDs/displays turn on correctly")
                
        elif command.startswith('test.failure.'):
            # Test simulation failure
            output.append("\nTest simulation failure:")
            output.append("ups.status: " + current_status.get('ups.status', 'N/A'))
            output.append("ups.test.result: " + current_status.get('ups.test.result', 'N/A'))
            
        elif starts_battery_test and success:
            output.extend(_monitor_battery_test(ups_target, baseline, current_status))

        elif command.startswith('test.battery.'):
            output.append("\nBattery test status:")
            output.append("ups.status: " + current_status.get('ups.status', 'N/A'))
            output.append("ups.test.result: " + current_status.get('ups.test.result', 'N/A'))
                    
        elif command.startswith('calibrate.'):
            # Calibration commands
            output.append("\nBattery calibration:")
            output.append("ups.status: " + current_status.get('ups.status', 'N/A'))
            output.append("battery.charge: " + current_status.get('battery.charge', 'N/A'))
            output.append("battery.runtime: " + current_status.get('battery.runtime', 'N/A'))
            
        elif command.startswith('load.'):
            # Management load commands
            output.append("\nLoad status:")
            for key in ['ups.status', 'output.voltage', 'ups.load', 'output.current']:
                if key in current_status:
                    output.append(f"{key}: {current_status[key]}")
                    
        elif command.startswith('outlet.'):
            # Specific outlet commands
            outlet_num = command.split('.')[1]
            output.append(f"\nOutlet {outlet_num} status:")
            for key in current_status:
                if key.startswith(f"outlet.{outlet_num}."):
                    output.append(f"{key}: {current_status[key]}")
                    
        elif command.startswith('shutdown.'):
            # Shutdown commands
            output.append("\nShutdown status:")
            output.append("ups.status: " + current_status.get('ups.status', 'N/A'))
            if 'ups.shutdown.return' in current_status:
                output.append("ups.shutdown.return: " + current_status['ups.shutdown.return'])
                
        elif command.startswith('bypass.'):
            # Bypass commands
            output.append("\nBypass status:")
            for key in ['ups.status', 'input.bypass.voltage', 'input.bypass.frequency']:
                if key in current_status:
                    output.append(f"{key}: {current_status[key]}")
        
        else:
            # Other commands
            output.append("\nUPS status:")
            output.append("ups.status: " + current_status.get('ups.status', 'N/A'))
            
        final_output = '\n'.join(output)
        # Ensure that the output is a valid string
        final_output = str(final_output) if final_output else "No output available"
        
        # Ensure UPSCommand model is initialized
        _init_models_if_needed()
        
        # Save in the database
        resolved_target_id = resolve_settings_target_id(target_id)
        with data_lock:
            cmd_log = UPSCommand(
                command=command_label,
                success=success,
                output=final_output
            )
            if hasattr(cmd_log, 'target_id'):
                cmd_log.target_id = resolved_target_id
            db.session.add(cmd_log)
            db.session.commit()
            
        # Notify the result via socket
        notify_command_executed(command_label, success, final_output)
        
        return success, final_output
        
    except CommandValidationError:
        raise
    except Exception as e:
        logger.error(f"Error in the execution of the command {command}: {str(e)}", exc_info=True)
        
        # Ensure UPSCommand model is initialized
        _init_models_if_needed()
        
        resolved_target_id = resolve_settings_target_id(target_id)
        with data_lock:
            cmd_log = UPSCommand(
                command=command_label,
                success=False,
                output=str(e)
            )
            if hasattr(cmd_log, 'target_id'):
                cmd_log.target_id = resolved_target_id
            db.session.add(cmd_log)
            db.session.commit()
        notify_command_executed(command_label, False, str(e))
        raise

def get_ups_status(ups_target):
    """Get the current status of the UPS"""
    try:
        logger.debug(f"Getting UPS status for {ups_target}")
        result = run_client([UPSC_BIN, ups_target])
        if result.returncode == 0:
            return parse_upsc_output(result.stdout)
        logger.error(f"Error getting UPS status: {client_error(result)}")
        return {}
    except Exception as e:
        logger.error(f"Error getting UPS status: {str(e)}")
        return {}

def get_command_stats(target_id=None):
    """
    Retrieve the command statistics
    Returns:
        dict: Command statistics
    """
    try:
        # Ensure UPSCommand model is initialized
        _init_models_if_needed()
        
        with data_lock:
            scoped_query, _ = _apply_command_scope(UPSCommand.query, target_id)
            # Total commands
            total_commands = scoped_query.count()
            
            # Commands with success/failure
            successful_commands = scoped_query.filter_by(success=True).count()
            failed_commands = scoped_query.filter_by(success=False).count()
            
            # Last 5 commands
            recent_commands = scoped_query.order_by(
                UPSCommand.timestamp.desc()
            ).limit(5).all()
            
            return {
                'total': total_commands,
                'successful': successful_commands,
                'failed': failed_commands,
                'recent': [cmd.to_dict() for cmd in recent_commands]
            }
            
    except Exception as e:
        logger.error(f"Error in the recovery of the statistics: {str(e)}")
        raise 
