import { aggregateSeries, type ApexPoint } from './powerPageSupport'
import { parseHistorySeries, parseStats, type MetricStats } from '../../lib/utils/measures'
import { asNullableNumber } from '../../lib/utils/numbers'
import { asRecord } from '../../lib/utils/records'

export type OutletGroup = {
  key: string
  label: string
  current: number | null
  available: boolean
  stats: MetricStats
  series: ApexPoint[]
}

export type OutletGroupsPayload = {
  groups: OutletGroup[]
  hasData: boolean
}

const OUTLET_REALPOWER_RE = /^outlet(?:[._][a-z0-9-]+)*[._]realpower$/i

function defaultStats(): MetricStats {
  return {
    min: 0,
    max: 0,
    avg: 0,
    current: 0,
    available: false,
  }
}

function canonicalOutletKey(key: string): string {
  return key.trim().toLowerCase().replace(/\./g, '_').replace(/_+/g, '_').replace(/^_|_$/g, '')
}

function outletLabel(key: string): string {
  const parts = canonicalOutletKey(key).split('_').slice(1, -1)
  return parts.length ? `Outlet ${parts.join(' ')}` : 'Outlet Total'
}

export function parseOutletGroupsPayload(payload: unknown): OutletGroupsPayload {
  const data = asRecord(asRecord(payload).data)
  const groupsRaw = Array.isArray(data.groups) ? data.groups : []
  const groups = groupsRaw
    .map((item) => {
      const row = asRecord(item)
      const key = canonicalOutletKey(String(row.key ?? ''))
      if (!OUTLET_REALPOWER_RE.test(key)) {
        return null
      }
      const stats = parseStats(row.stats)
      return {
        key,
        label: String(row.label ?? outletLabel(key)),
        current: asNullableNumber(row.current),
        available: Boolean(row.available),
        stats,
        series: parseHistorySeries(row.series).map((point) => ({ x: point.timestamp, y: point.value })),
      }
    })
    .filter((item): item is OutletGroup => item !== null)

  return {
    groups,
    hasData: Boolean(data.has_data) || groups.some((group) => group.available || group.series.length > 0),
  }
}

export function extractRealtimeOutletGroups(payload: Record<string, unknown>): OutletGroup[] {
  return Object.entries(payload)
    .map((entry): OutletGroup | null => {
      const [rawKey, value] = entry
      const key = canonicalOutletKey(rawKey)
      const current = asNullableNumber(value)
      if (!OUTLET_REALPOWER_RE.test(key) || current === null) {
        return null
      }
      return {
        key,
        label: outletLabel(key),
        current,
        available: true,
        stats: defaultStats(),
        series: [],
      }
    })
    .filter((item): item is OutletGroup => item !== null)
}

export function mergeOutletGroups(serverGroups: OutletGroup[], realtimeGroups: OutletGroup[]): OutletGroup[] {
  const merged = new Map<string, OutletGroup>()
  for (const group of serverGroups) {
    merged.set(group.key, group)
  }
  for (const group of realtimeGroups) {
    const existing = merged.get(group.key)
    merged.set(group.key, existing ? { ...existing, current: group.current, available: true } : group)
  }
  return [...merged.values()]
}

export function outletChartSeries(groups: OutletGroup[]) {
  return groups
    .filter((group) => group.series.length > 0)
    .map((group) => ({
      name: group.label,
      data: aggregateSeries(group.series),
    }))
}
