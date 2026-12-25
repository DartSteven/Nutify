/** Report periods and modules known to the server. */

import { displayToday } from '../../lib/utils/displayTimezone'
import { resolveRollingPeriod } from '../../lib/utils/reportPeriods'

export const PERIOD_LABELS: Record<string, string> = {
  yesterday: 'Yesterday',
  last_week: 'Last 7 Days',
  last_month: 'Last 30 Days',
  last_year: 'Last 12 Months',
  daily: 'Daily',
  weekly: 'Weekly',
  monthly: 'Monthly',
  range: 'Range',
  custom: 'Custom',
}

export const REPORT_PRESETS = ['yesterday', 'last_week', 'last_month', 'last_year']
export const SCHEDULE_PERIODS = [...REPORT_PRESETS, 'weekly', 'monthly', 'range']

export const MODULE_LABELS: Record<string, string> = {
  energy: 'Energy',
  power: 'Power',
  battery: 'Battery',
  voltage: 'Voltage',
  events: 'Events',
  ups_info: 'UPS Info',
}

/** The scheduler counts the days of the week from Sunday. */
export const SCHEDULE_DAYS = [1, 2, 3, 4, 5, 6, 0]

export function scheduleDayName(day: number): string {
  // 4 January 2026 is a Sunday.
  return new Intl.DateTimeFormat(document.documentElement.lang, { weekday: 'short', timeZone: 'UTC' })
    .format(Date.UTC(2026, 0, 4 + day))
}

function dateInputValue(value: Date): string {
  const month = String(value.getMonth() + 1).padStart(2, '0')
  return `${value.getFullYear()}-${month}-${String(value.getDate()).padStart(2, '0')}`
}

export function rangeForPreset(preset: string): { from: string; to: string } | null {
  const today = displayToday()
  if (preset === 'yesterday') {
    const yesterday = dateInputValue(new Date(today.getFullYear(), today.getMonth(), today.getDate() - 1))
    return { from: yesterday, to: yesterday }
  }
  if (preset === 'last_week' || preset === 'last_month' || preset === 'last_year') {
    return resolveRollingPeriod(preset, today)
  }
  return null
}

export function errorText(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback
}
