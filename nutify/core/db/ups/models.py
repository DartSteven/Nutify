"""
UPS Models Module.
This module defines functions for creating dynamic UPS models.
"""

# Global variables for model caching
_UPSStaticData = None
_UPSDynamicData = None

# Correct definition of static UPS fields (fields that don't change)
STATIC_FIELDS = {
    # Device info
    'device.model', 'device.mfr', 'device.serial', 'device.type', 'device.description',
    'device.contact', 'device.location', 'device.part', 'device.macaddr', 'device.usb_version',
    
    # UPS info
    'ups.model', 'ups.mfr', 'ups.mfr.date', 'ups.serial', 'ups.vendorid',
    'ups.productid', 'ups.firmware', 'ups.firmware.aux', 'ups.type', 'ups.id',
    'ups.display.language', 'ups.contacts',
    
    # Battery static info
    'battery.type', 'battery.date', 'battery.mfr.date', 'battery.packs',
    'battery.packs.external', 'battery.protection',
    
    # Driver info
    'driver.name', 'driver.version', 'driver.version.internal',
    'driver.version.data', 'driver.version.usb'
}

# Correct definition of dynamic UPS fields (fields that change)
DYNAMIC_FIELDS = {
    # Device dynamic info
    'device.uptime', 'device.count',

    # UPS dynamic info
    'ups.status', 'ups.alarm', 'ups.time', 'ups.date', 'ups.temperature',
    'ups.load', 'ups.load.high', 'ups.delay.start', 'ups.delay.reboot', 'ups.delay.shutdown',
    'ups.timer.start', 'ups.timer.reboot', 'ups.timer.shutdown', 'ups.test.interval',
    'ups.test.result', 'ups.test.date', 'ups.display.language', 'ups.efficiency',
    'ups.power', 'ups.power.nominal', 'ups.realpower', 'ups.realpower.nominal',
    'ups.beeper.status', 'ups.watchdog.status', 'ups.start.auto', 'ups.start.battery',
    'ups.start.reboot', 'ups.shutdown',

    # Input measurements
    'input.voltage', 'input.voltage.maximum', 'input.voltage.minimum', 'input.voltage.status',
    'input.voltage.nominal', 'input.voltage.extended', 'input.transfer.low', 'input.transfer.high',
    'input.sensitivity', 'input.frequency', 'input.frequency.nominal', 'input.current',
    'input.current.nominal', 'input.realpower', 'input.realpower.nominal',

    # Output measurements
    'output.voltage', 'output.voltage.nominal', 'output.frequency', 'output.frequency.nominal',
    'output.current', 'output.current.nominal',

    # Battery measurements
    'battery.charge', 'battery.charge.low', 'battery.charge.warning', 'battery.voltage',
    'battery.voltage.nominal', 'battery.current', 'battery.temperature', 'battery.runtime',
    'battery.runtime.low', 'battery.alarm.threshold',

    # Ambient measurements
    'ambient.temperature', 'ambient.humidity', 'ambient.temperature.high',
    'ambient.temperature.low', 'ambient.humidity.high', 'ambient.humidity.low'
}
