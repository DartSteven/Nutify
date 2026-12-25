/** Time-of-use prices and period comparisons. */

import { requestSettingsJson } from './settingsShared'

export type TariffRule = {
  name: string
  price: number
  months: number[]
  weekdays: number[]
  start: string
  end: string
  day_type: string
}

export type TariffDocument = {
  enabled: boolean
  rules: TariffRule[]
  special_days: Record<string, string>
}

export type CurrentRate = {
  price_per_kwh: number
  period_name: string
  time_of_use: boolean
  currency: string
  currency_symbol: string
}

export type EnergyPeriod = {
  key: string
  from: string
  to: string
  has_data: boolean
  energy_wh: number
  cost: number
  avg_load: number | null
  co2_kg: number
}

export async function getTariff(targetId: number | null): Promise<TariffDocument> {
  const payload = await requestSettingsJson('/api/energy/tariff', {}, targetId)
  return payload.data as TariffDocument
}

export async function saveTariff(document: TariffDocument, targetId: number | null): Promise<TariffDocument> {
  const payload = await requestSettingsJson(
    '/api/energy/tariff',
    { method: 'POST', body: JSON.stringify(document) },
    targetId,
  )
  return payload.data as TariffDocument
}

export async function getCurrentRate(targetId: number | null): Promise<CurrentRate> {
  const payload = await requestSettingsJson('/api/energy/rate', {}, targetId)
  return payload.data as CurrentRate
}

export async function getEnergyComparisons(targetId: number | null): Promise<{ currency_symbol: string; periods: EnergyPeriod[] }> {
  const payload = await requestSettingsJson('/api/energy/comparisons', {}, targetId)
  return payload.data as { currency_symbol: string; periods: EnergyPeriod[] }
}
