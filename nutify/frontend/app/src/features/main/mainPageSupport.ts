/**
 * Mainpagesupport.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { STATUS_EVENT_ICONS, STATUS_EVENT_LABELS, STATUS_EVENT_SEVERITY } from '../../lib/upsStatusEvents'
import { asNullableNumber } from '../../lib/utils/numbers'

export type MainEvent = {
  event_type: string
  timestamp_utc_begin: string | null
  acknowledged: boolean
}

export type AlertGroup = {
  eventType: string
  channels: Array<'email' | 'ntfy' | 'telegram' | 'webhook'>
}

export type ActiveSchedule = {
  id: number
  time: string
  days: number[]
  reports: string[]
  enabled: boolean
}

export type MainPanelData = {
  events: MainEvent[]
  alerts: AlertGroup[]
  schedules: ActiveSchedule[]
}

export type NotificationRow = {
  event_type: string
  enabled: boolean
  channel: 'email' | 'ntfy' | 'telegram' | 'webhook'
}

const EVENT_LABELS: Record<string, string> = {
  ONBATT: 'On Battery',
  ONLINE: 'Online',
  LOWBATT: 'Low Battery',
  COMMOK: 'Communication OK',
  COMMBAD: 'Communication Lost',
  SHUTDOWN: 'Shutdown',
  REPLBATT: 'Replace Battery',
  NOCOMM: 'No Communication',
  NOPARENT: 'No Parent',
  ...STATUS_EVENT_LABELS,
}

const EVENT_ICONS: Record<string, string> = {
  ONBATT: 'fas fa-battery-quarter',
  ONLINE: 'fas fa-plug',
  LOWBATT: 'fas fa-battery-empty',
  COMMOK: 'fas fa-check-circle',
  COMMBAD: 'fas fa-times-circle',
  NOCOMM: 'fas fa-plug-circle-xmark',
  SHUTDOWN: 'fas fa-power-off',
  REPLBATT: 'fas fa-exclamation-triangle',
  ...STATUS_EVENT_ICONS,
}

const ALERT_SEVERITY: Record<string, string> = {
  LOWBATT: 'critical',
  ONBATT: 'warning',
  COMMBAD: 'critical',
  NOCOMM: 'critical',
  SHUTDOWN: 'critical',
  REPLBATT: 'warning',
  NOPARENT: 'warning',
  ...STATUS_EVENT_SEVERITY,
}

export function asRecord(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return {}
  }
  return value as Record<string, unknown>
}

export function formatMetricValue(type: 'battery' | 'runtime' | 'power' | 'load', value: unknown): string {
  const numeric = asNullableNumber(value)
  if (numeric === null) {
    return '--'
  }

  if (type === 'battery' || type === 'load') {
    return `${numeric.toFixed(1)} %`
  }

  if (type === 'runtime') {
    return `${Math.round(numeric / 60)} min`
  }

  if (numeric >= 1000) {
    return `${(numeric / 1000).toFixed(2)} kW`
  }

  return `${numeric.toFixed(1)} W`
}

export function formatEventType(eventType: string): string {
  if (!eventType) {
    return 'Unknown'
  }
  return EVENT_LABELS[eventType] ?? eventType
}

export function getEventIcon(eventType: string): string {
  return EVENT_ICONS[eventType] ?? 'fas fa-info-circle'
}

export function getAlertSeverity(eventType: string): string {
  return ALERT_SEVERITY[eventType] ?? 'info'
}

export function getAlertIcon(severity: string): string {
  if (severity === 'critical') {
    return 'fas fa-exclamation-circle'
  }
  if (severity === 'warning') {
    return 'fas fa-exclamation-triangle'
  }
  return 'fas fa-info-circle'
}

export function formatScheduleDays(days: number[]): string {
  const dayNames = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
  return days.map((day) => dayNames[day] ?? '?').join(', ')
}

export function formatEventTime(value: string | null, timezone: string): string {
  if (!value) {
    return 'N/A'
  }

  let normalized = value
  if (!normalized.endsWith('Z') && !normalized.match(/[+-]\d{2}:\d{2}$/)) {
    normalized = `${normalized}Z`
  }

  const parsed = new Date(normalized)
  if (Number.isNaN(parsed.getTime())) {
    return 'Invalid Date'
  }

  return parsed.toLocaleString(undefined, { timeZone: timezone })
}

export function convertUtcTimeToLocal(utcTime: string, timezone: string): string {
  const [hourRaw, minuteRaw] = utcTime.split(':')
  const hour = Number(hourRaw)
  const minute = Number(minuteRaw)
  if (!Number.isFinite(hour) || !Number.isFinite(minute)) {
    return utcTime
  }

  const now = new Date()
  const utcDate = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), hour, minute, 0))

  return new Intl.DateTimeFormat(undefined, {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: timezone,
  }).format(utcDate)
}
