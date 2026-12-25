/**
 * UPS status events.
 *
 * Events for UPS states beyond line power, battery and communication. States
 * that begin and end use the same code with a NOT prefix for the end.
 */

type StatusEvent = {
  code: string
  label: string
  endLabel?: string
  icon: string
  severity: 'critical' | 'warning' | 'info'
  description: string
}

export const STATUS_EVENTS: StatusEvent[] = [
  { code: 'FSD', label: 'Forced Shutdown', icon: 'fa-power-off', severity: 'critical', description: 'Notify when a forced shutdown is requested' },
  { code: 'OFF', label: 'Output Off', endLabel: 'Output On', icon: 'fa-toggle-off', severity: 'critical', description: 'Notify when the UPS output is switched off or on again' },
  { code: 'OVER', label: 'Overloaded', endLabel: 'Overload Cleared', icon: 'fa-weight-hanging', severity: 'critical', description: 'Notify when an overload begins and ends' },
  { code: 'BYPASS', label: 'On Bypass', endLabel: 'Bypass Ended', icon: 'fa-random', severity: 'warning', description: 'Notify when bypass mode begins and ends' },
  { code: 'ALARM', label: 'UPS Alarm', endLabel: 'Alarm Cleared', icon: 'fa-bell', severity: 'critical', description: 'Notify when the UPS raises or clears an alarm' },
  { code: 'CAL', label: 'Calibration', endLabel: 'Calibration Ended', icon: 'fa-balance-scale', severity: 'info', description: 'Notify when runtime calibration begins and ends' },
  { code: 'ECO', label: 'ECO Mode', endLabel: 'ECO Mode Ended', icon: 'fa-leaf', severity: 'info', description: 'Notify when high-efficiency mode begins and ends' },
  { code: 'TRIM', label: 'Trimming Voltage', endLabel: 'Trim Ended', icon: 'fa-arrow-down', severity: 'info', description: 'Notify when a high input voltage is corrected' },
  { code: 'BOOST', label: 'Boosting Voltage', endLabel: 'Boost Ended', icon: 'fa-arrow-up', severity: 'info', description: 'Notify when a low input voltage is corrected' },
]

function byCode(value: (event: StatusEvent) => string, endValue: (event: StatusEvent) => string): Record<string, string> {
  return Object.fromEntries(
    STATUS_EVENTS.flatMap((event) => [
      [event.code, value(event)],
      ...(event.endLabel ? [[`NOT${event.code}`, endValue(event)]] : []),
    ]),
  )
}

export const STATUS_EVENT_LABELS = byCode((event) => event.label, (event) => event.endLabel ?? event.label)
export const STATUS_EVENT_ICONS = byCode((event) => `fas ${event.icon}`, () => 'fas fa-check-circle')
export const STATUS_EVENT_SEVERITY = byCode((event) => event.severity, () => 'info')
