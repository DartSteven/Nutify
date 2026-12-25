"""Card texts for UPS states beyond line power, battery and communication."""

from __future__ import annotations

from typing import Any, Dict


def _spec(code: str, severity: str, title: str, message: str, status: str, detail: str) -> Dict[str, Any]:
    accent = {'critical': 'red', 'warning': 'amber', 'success': 'green', 'info': 'blue'}[severity]
    icon = {'critical': 'alert_triangle', 'warning': 'alert_triangle', 'success': 'check_circle', 'info': 'info'}[severity]
    return {
        'id': f'ups_{code.lower()}',
        'severity': severity,
        'title': title,
        'message': message,
        'icon': {'name': icon, 'style': 'glow'},
        'theme': {'accent': accent, 'background': 'dark_glass'},
        'status_label': 'Status',
        'status_value': status,
        'details': [detail],
    }


STATUS_EVENT_CATALOG: Dict[str, Dict[str, Any]] = {
    code: _spec(code, *texts)
    for code, texts in {
        'FSD': (
            'critical', 'UPS FORCED SHUTDOWN', 'A forced shutdown has been requested.',
            'FORCED SHUTDOWN', 'Systems powered by this UPS are being stopped.'),
        'OFF': (
            'critical', 'UPS OUTPUT OFF', 'UPS output is switched off.',
            'OFF', 'Connected equipment is not powered by the UPS.'),
        'NOTOFF': (
            'success', 'UPS OUTPUT ON', 'UPS output is switched on again.',
            'ON', 'Connected equipment is powered by the UPS.'),
        'OVER': (
            'critical', 'UPS OVERLOADED', 'The load exceeds the UPS capacity.',
            'OVERLOADED', 'Reduce the connected load.'),
        'NOTOVER': (
            'success', 'UPS OVERLOAD CLEARED', 'The load is within the UPS capacity again.',
            'LOAD NORMAL', 'The overload condition has ended.'),
        'BYPASS': (
            'warning', 'UPS ON BYPASS', 'The load is powered directly from the mains.',
            'BYPASS', 'Connected equipment is not protected by the battery.'),
        'NOTBYPASS': (
            'success', 'UPS BYPASS ENDED', 'Bypass mode has ended.',
            'BYPASS ENDED', 'The load is no longer fed directly from the mains.'),
        'ALARM': (
            'critical', 'UPS ALARM', 'The UPS reports an active alarm.',
            'ALARM', 'Check the UPS display and logs.'),
        'NOTALARM': (
            'success', 'UPS ALARM CLEARED', 'The UPS no longer reports an alarm.',
            'NO ALARM', 'The alarm condition has ended.'),
        'CAL': (
            'info', 'UPS CALIBRATION', 'Runtime calibration is in progress.',
            'CALIBRATING', 'The battery is discharged on purpose during calibration.'),
        'NOTCAL': (
            'success', 'UPS CALIBRATION ENDED', 'Runtime calibration has ended.',
            'CALIBRATION ENDED', 'The battery recharges after calibration.'),
        'ECO': (
            'info', 'UPS ECO MODE', 'The UPS runs in high-efficiency mode.',
            'ECO', 'The load is fed from the mains to save energy.'),
        'NOTECO': (
            'info', 'UPS ECO MODE ENDED', 'The UPS left high-efficiency mode.',
            'ECO ENDED', 'The UPS is back in its normal mode.'),
        'TRIM': (
            'info', 'UPS TRIMMING VOLTAGE', 'The UPS is lowering a high input voltage.',
            'TRIM', 'Input voltage is above the normal range.'),
        'NOTTRIM': (
            'info', 'UPS TRIM ENDED', 'Input voltage no longer needs trimming.',
            'TRIM ENDED', 'Input voltage is back in the normal range.'),
        'BOOST': (
            'info', 'UPS BOOSTING VOLTAGE', 'The UPS is raising a low input voltage.',
            'BOOST', 'Input voltage is below the normal range.'),
        'NOTBOOST': (
            'info', 'UPS BOOST ENDED', 'Input voltage no longer needs boosting.',
            'BOOST ENDED', 'Input voltage is back in the normal range.'),
    }.items()
}
