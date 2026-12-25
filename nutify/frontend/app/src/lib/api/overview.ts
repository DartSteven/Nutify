/** Aggregated history of one UPS for the home page. */

import { requestSettingsJson } from './settingsShared'

export type OverviewPoint = {
  timestamp: number
  watts: number | null
  battery_charge: number | null
  battery_runtime: number | null
  input_voltage: number | null
}

export type OverviewWeek = {
  days: number
  energy_wh: number
  cost: number
  peak_watts: number | null
  events: number
}

export type EventKind = 'cut' | 'warning' | 'info'

export type Overview = {
  timezone: string
  currency_symbol: string
  today: {
    series: OverviewPoint[]
    measured_minutes: number
    energy_wh: number
    cost: number
    co2_kg: number
    peak_watts: number | null
    peak_at: number | null
    voltage_min: number | null
    voltage_max: number | null
    bands: Array<{ name: string; price: number; energy_wh: number; cost: number }>
  }
  rate: {
    name: string
    price: number
    time_of_use: boolean
    next: { name: string; price: number; time: string } | null
  }
  days: Array<{ date: string; energy_wh: number | null; cost: number | null }>
  week_load: Array<{ date: string; hours: Array<number | null> }>
  this_week: OverviewWeek
  previous_week: OverviewWeek
  peak_watts: number | null
  best_runtime: number | null
  measured_seconds: number
  cuts: { count: number; seconds: number }
  last_cut: { begin: string; seconds: number | null } | null
  calendar: {
    from: string
    to: string
    first_data: string | null
    days: Record<string, { kind: EventKind; count: number }>
  }
}

export async function getOverview(targetId: number | null): Promise<Overview> {
  const payload = await requestSettingsJson('/api/overview', {}, targetId)
  return payload.data as Overview
}
