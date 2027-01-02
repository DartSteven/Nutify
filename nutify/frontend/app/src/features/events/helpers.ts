/**
 * Helpers.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { t } from '../../i18n/translate'
import type { EventsApiRow } from '../../lib/api/events'
import { STATUS_EVENT_LABELS } from '../../lib/upsStatusEvents'

export type NotificationPermission = 'default' | 'denied' | 'granted'

export const EVENT_TYPE_LABELS: Record<string, string> = {
  ONBATT: 'On Battery',
  ONLINE: 'Online',
  LOWBATT: 'Low Battery',
  COMMOK: 'Comm OK',
  COMMBAD: 'Comm Bad',
  SHUTDOWN: 'Shutdown',
  REPLBATT: 'Replace Battery',
  NOCOMM: 'No Communication',
  NOPARENT: 'No Parent',
  ...STATUS_EVENT_LABELS,
}

export function parseDate(timestamp: string | null): Date | null {
  if (!timestamp) {
    return null
  }

  let value = timestamp
  if (typeof value === 'string' && !value.endsWith('Z') && !value.match(/[+-]\d{2}:\d{2}$/)) {
    value = `${value}Z`
  }

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return null
  }
  return date
}

export function formatEventType(eventType: string): string {
  return EVENT_TYPE_LABELS[eventType] ?? eventType
}

export function formatDateTime(timestamp: string | null, timezone: string): string {
  const date = parseDate(timestamp)
  if (!date) {
    return 'N/A'
  }

  try {
    return date.toLocaleString([], {
      timeZone: timezone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    })
  } catch {
    return date.toLocaleString()
  }
}

export function getEventDurationLabel(row: EventsApiRow): string {
  if (row.event_type !== 'ONBATT') {
    return ''
  }

  const start = parseDate(row.timestamp_utc_begin)
  const end = parseDate(row.timestamp_utc_end)

  if (!start) {
    return ''
  }
  if (!end) {
    return 'In progress...'
  }

  const diffInSeconds = Math.floor((end.getTime() - start.getTime()) / 1000)
  if (diffInSeconds < 0) {
    return 'Invalid duration'
  }
  const minutes = Math.floor(diffInSeconds / 60)
  const seconds = diffInSeconds % 60
  return `${minutes}m ${seconds}s`
}

export function formatDuration(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
  const remainder = Math.floor(seconds % 60)
  return `${minutes}m ${remainder}s`
}

/** Return the event codes whose label or code contains the text. */
export function matchingEventTypes(search: string): string[] {
  const text = search.trim().toLowerCase()
  return Object.entries(EVENT_TYPE_LABELS)
    .filter(([code, label]) => `${code} ${label} ${t(label)}`.toLowerCase().includes(text))
    .map(([code]) => code)
}
