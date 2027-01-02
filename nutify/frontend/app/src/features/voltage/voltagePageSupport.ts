/**
 * Voltagepagesupport.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { formatChartAxisTimestamp } from '../../lib/utils/chartDateTime'
import { parseHistorySeries, type Point } from '../../lib/utils/measures'
import { asNullableNumber } from '../../lib/utils/numbers'
import { asRecord } from '../../lib/utils/records'

export function parseHasHourData(payload: unknown): boolean {
  if (!payload || typeof payload !== 'object') {
    return false
  }

  const directValue = (payload as { has_data?: unknown }).has_data
  if (typeof directValue === 'boolean') {
    return directValue
  }

  const nestedValue = (payload as { data?: { has_data?: unknown } }).data?.has_data
  if (typeof nestedValue === 'boolean') {
    return nestedValue
  }

  return false
}

export function formatVoltageTime(
  value: number | string,
  timezone: string,
  includeDate = false,
): string {
  return formatChartAxisTimestamp(value, timezone, includeDate)
}

export function lastPositiveValue(points: Array<{ value: number }>): number | null {
  for (let index = points.length - 1; index >= 0; index -= 1) {
    const value = Number(points[index]?.value)
    if (Number.isFinite(value) && value > 0) {
      return value
    }
  }
  return null
}

export function parseHistoryPayload(payload: unknown): Record<string, Point[]> {
  const source = asRecord(asRecord(payload).data)
  return {
    input_voltage: parseHistorySeries(source.input_voltage),
    output_voltage: parseHistorySeries(source.output_voltage),
    input_voltage_nominal: parseHistorySeries(source.input_voltage_nominal),
    input_transfer_low: parseHistorySeries(source.input_transfer_low),
    input_transfer_high: parseHistorySeries(source.input_transfer_high),
  }
}

export function metricCurrent(metrics: Record<string, unknown>, history: Record<string, Point[]>, key: string) {
  const direct = asNullableNumber(metrics[key])
  if (direct !== null) {
    return direct
  }

  const values = history[key]
  if (!Array.isArray(values) || values.length === 0) {
    return 0
  }
  return values[values.length - 1].value
}
