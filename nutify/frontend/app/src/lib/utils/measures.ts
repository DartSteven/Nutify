/** Statistics, history, and current readings as returned by the measurement APIs. */

import { asNullableNumber, asNumber } from './numbers'
import { asRecord } from './records'

export type MetricStats = {
  min: number
  max: number
  avg: number
  current: number
  available: boolean
}

export type Point = {
  timestamp: number
  value: number
}

type PeriodQuery = {
  mode: 'realtime' | 'today' | 'day' | 'range'
  selectedDate: string
  rangeFrom: string
  rangeTo: string
}

export function parseStats(value: unknown): MetricStats {
  const row = asRecord(value)
  return {
    min: asNumber(row.min),
    max: asNumber(row.max),
    avg: asNumber(row.avg),
    current: asNumber(row.current),
    available: Boolean(row.available),
  }
}

export function parseStatsPayload(payload: unknown): Record<string, MetricStats> {
  const source = asRecord(asRecord(payload).data)
  return Object.fromEntries(Object.entries(source).map(([key, value]) => [key, parseStats(value)]))
}

export function parseMetricsPayload(payload: unknown): Record<string, unknown> {
  return asRecord(asRecord(payload).data)
}

/** The samples of one reading; moments without a value are left out, not drawn as zero. */
export function parseHistorySeries(value: unknown): Point[] {
  if (!Array.isArray(value)) {
    return []
  }
  return value.flatMap((item) => {
    const row = asRecord(item)
    const timestamp = asNumber(row.timestamp)
    const reading = asNullableNumber(row.value)
    return timestamp > 0 && reading !== null ? [{ timestamp, value: reading }] : []
  })
}

/** The latest value of a reading, or null when the UPS does not provide it. */
export function readCurrent(
  stats: Record<string, MetricStats>,
  metrics: Record<string, unknown>,
  key: string,
): number | null {
  return stats[key]?.available ? stats[key].current : asNullableNumber(metrics[key])
}

export function formatReading(value: number | null, unit: string, divisor = 1): string {
  return value === null ? '–' : `${(value / divisor).toFixed(1)}${unit}`
}

/** The query of a measurement API; `dayParameter` is how that API names the chosen day. */
export function buildPeriodQuery(
  period: PeriodQuery,
  dayParameter: 'selected_date' | 'selected_day',
  realtimeWindow?: { fromTime: string; toTime: string },
): URLSearchParams {
  const params = new URLSearchParams({ period: period.mode })
  if (period.mode === 'realtime' && realtimeWindow) {
    params.set('from_time', realtimeWindow.fromTime)
    params.set('to_time', realtimeWindow.toTime)
  } else if (period.mode === 'day') {
    params.set(dayParameter, period.selectedDate)
  } else if (period.mode === 'range') {
    params.set('from_time', period.rangeFrom)
    params.set('to_time', period.rangeTo)
  }
  return params
}
