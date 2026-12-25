/**
 * Device details, user-entered facts and measurement trends.
 */

import type { PeriodSelection } from '../../components/PeriodToolbar'
import { requestSettingsJson } from './settingsShared'

export type DeviceFact = {
  value: string
  reported: string
  source: 'user' | 'ups' | 'unknown'
}

export type DeviceProfile = {
  battery_type: string
  battery_install_date: string
  battery_mfr_date: string
  device_description: string
  card_serial: string
}

export type DeviceOutlet = {
  key: string
  number: number
  is_group: boolean
  name: string
  on: boolean | null
  status: string
  switchable: boolean | null
  delay_shutdown: number | null
  delay_start: number | null
  timer_shutdown: number | null
  timer_start: number | null
  load: number | null
  realpower: number | null
  current: number | null
}

export type DeviceDelay = {
  variable: string
  kind: 'delay' | 'timer'
  action: string
  seconds: number
  running: boolean
}

export type DeviceDetails = {
  online: boolean
  status: string
  battery: {
    type: DeviceFact
    install_date: DeviceFact
    mfr_date: DeviceFact
    packs: string
    packs_bad: string
    status: string
    charger_type: string
    charger_status: string
  }
  self_test: { result: string; date: string }
  output: { current: number | null; frequency: number | null; voltage: number | null }
  card: { description: DeviceFact; serial: DeviceFact }
  uptime_seconds: number | null
  outlets: DeviceOutlet[]
  delays: DeviceDelay[]
  profile: DeviceProfile
}

export type TrendGroup =
  | 'voltage' | 'current' | 'frequency' | 'power' | 'load' | 'efficiency' | 'temperature' | 'humidity'

export type DeviceTrend = {
  key: string
  label: string
  group: TrendGroup
  unit: string
  current: number
  min: number | null
  max: number | null
  avg: number | null
  series: Array<{ timestamp: number; value: number }>
}

export function deviceDetailsKey(targetId: number | null) {
  return ['device', 'details', targetId] as const
}

export async function getDeviceDetails(targetId: number | null): Promise<DeviceDetails> {
  const payload = await requestSettingsJson('/api/device/details', {}, targetId)
  return payload.data as DeviceDetails
}

export async function saveDeviceProfile(
  input: Partial<DeviceProfile>,
  targetId: number | null,
): Promise<DeviceDetails> {
  const payload = await requestSettingsJson(
    '/api/device/profile',
    { method: 'POST', body: JSON.stringify(input) },
    targetId,
  )
  return payload.data as DeviceDetails
}

export async function getDeviceTrends(
  groups: TrendGroup[],
  period: PeriodSelection,
  targetId: number | null,
): Promise<DeviceTrend[]> {
  const params = new URLSearchParams({ groups: groups.join(','), period: period.mode })
  if (period.mode === 'day') {
    params.set('selected_date', period.selectedDate)
  } else if (period.mode === 'range') {
    params.set('from_time', period.rangeFrom)
    params.set('to_time', period.rangeTo)
  }
  const payload = await requestSettingsJson(`/api/device/trends?${params.toString()}`, {}, targetId)
  return (payload.data as { metrics: DeviceTrend[] }).metrics
}

export async function getCommandNames(targetId: number | null): Promise<string[]> {
  const payload = await requestSettingsJson('/api/upscmd/list', {}, targetId)
  const commands = Array.isArray(payload.commands) ? payload.commands : []
  return commands.map((item) => (typeof item === 'string' ? item : String((item as { name?: unknown }).name ?? '')))
}

export async function executeCommand(command: string, targetId: number | null): Promise<string> {
  const payload = await requestSettingsJson(
    '/api/upscmd/execute',
    { method: 'POST', body: JSON.stringify({ command }) },
    targetId,
  )
  const output = String(payload.output ?? payload.error ?? '')
  if (!payload.success) {
    throw new Error(output || 'The UPS rejected the command')
  }
  return output
}
