/**
 * Formatters.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import type { DateFormatPreference } from './timePreferences'

export function formatPercent(value: unknown, digits = 1): string {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) {
    return '-'
  }
  return `${numeric.toFixed(digits)}%`
}

export function formatWatts(value: unknown, digits = 1): string {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) {
    return '-'
  }
  return `${numeric.toFixed(digits)}W`
}

export function formatClock(
  timestamp: number,
  timezone = 'UTC',
  mode: '24h' | 'ampm' = '24h',
): string {
  const useAmPm = mode === 'ampm'
  return new Intl.DateTimeFormat(useAmPm ? 'en-US' : 'en-GB', {
    hour: useAmPm ? 'numeric' : '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: useAmPm,
    hourCycle: useAmPm ? 'h12' : 'h23',
    timeZone: timezone,
  }).format(new Date(timestamp))
}

/** Short name of a zone such as UTC, or nothing when its clock shows the same time as the browser. */
export function foreignZoneName(timestamp: number, timezone: string): string {
  const clock = (zone?: string) => new Intl.DateTimeFormat('en-GB', {
    dateStyle: 'short',
    timeStyle: 'short',
    timeZone: zone,
  }).format(new Date(timestamp))
  if (clock(timezone) === clock()) {
    return ''
  }
  return new Intl.DateTimeFormat('en-GB', { timeZone: timezone, timeZoneName: 'short' })
    .formatToParts(new Date(timestamp))
    .find((part) => part.type === 'timeZoneName')?.value ?? timezone
}

export function formatDate(timestamp: number, timezone: string, format: DateFormatPreference): string {
  if (format === 'none') {
    return ''
  }
  const date = new Date(timestamp)
  if (format === 'system') {
    return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeZone: timezone }).format(date)
  }
  if (format === 'weekday') {
    return new Intl.DateTimeFormat(undefined, { dateStyle: 'full', timeZone: timezone }).format(date)
  }
  const iso = new Intl.DateTimeFormat('en-CA', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    timeZone: timezone,
  }).format(date)
  const [year, month, day] = iso.split('-')
  return { iso, dmy: `${day}/${month}/${year}`, mdy: `${month}/${day}/${year}`, dots: `${day}.${month}.${year}` }[format]
}
