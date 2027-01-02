/** Data helpers of the Power page. */

import { parseHistorySeries } from '../../lib/utils/measures'
import { asNullableNumber } from '../../lib/utils/numbers'
import { asRecord } from '../../lib/utils/records'

export type ApexPoint = {
  x: number
  y: number
}

export function parseHistoryPayload(payload: unknown) {
  const source = asRecord(asRecord(payload).data)
  return {
    realPower: parseHistorySeries(source.ups_realpower),
    inputVoltage: parseHistorySeries(source.input_voltage),
  }
}

export function aggregateSeries(points: ApexPoint[], maxPoints = 1200): ApexPoint[] {
  if (points.length <= maxPoints) {
    return points
  }

  if (maxPoints <= 2) {
    return [points[0], points[points.length - 1]]
  }

  const interior = points.slice(1, -1)
  if (interior.length === 0) {
    return points.slice(0, maxPoints)
  }

  const bucketCount = Math.max(1, Math.floor((maxPoints - 2) / 2))
  const bucketSize = Math.max(1, Math.ceil(interior.length / bucketCount))
  const sampled: ApexPoint[] = [points[0]]

  for (let start = 0; start < interior.length; start += bucketSize) {
    const bucket = interior.slice(start, start + bucketSize)
    if (!bucket.length) {
      continue
    }
    const low = bucket.reduce((best, current) => (current.y < best.y ? current : best), bucket[0])
    const high = bucket.reduce((best, current) => (current.y > best.y ? current : best), bucket[0])
    if (low.x <= high.x) {
      sampled.push(low)
      if (high !== low) {
        sampled.push(high)
      }
    } else {
      sampled.push(high)
      if (low !== high) {
        sampled.push(low)
      }
    }
  }

  sampled.push(points[points.length - 1])
  const sorted = [...sampled].sort((a, b) => a.x - b.x)
  const deduped = new Map<number, ApexPoint>()
  for (const point of sorted) {
    deduped.set(point.x, point)
  }
  const compact = [...deduped.values()]
  if (compact.length <= maxPoints) {
    return compact
  }

  const middle = compact.slice(1, -1)
  const keepMiddle = maxPoints - 2
  const step = Math.max(1, Math.ceil(middle.length / keepMiddle))
  return [compact[0], ...middle.filter((_, index) => index % step === 0).slice(0, keepMiddle), compact[compact.length - 1]]
}

export function readRealtimePower(payload: Record<string, unknown>): number | null {
  const direct = asNullableNumber(payload.ups_realpower)
  if (direct !== null) {
    return Math.max(direct, 0)
  }
  const fallback = asNullableNumber(payload.ups_power)
  if (fallback !== null) {
    return Math.max(fallback, 0)
  }
  return null
}
