/** Current values of the UPS, read from the realtime snapshot. */

import { formatUpsStatus, isAttentionStatus, isOfflineStatus } from '../../../components/topbarHelpers'
import { asNullableNumber } from '../../../lib/utils/numbers'

export type ConsoleReading = {
  state: 'waiting' | 'offline' | 'battery' | 'attention' | 'online'
  statusText: string
  charge: number | null
  runtimeMinutes: number | null
  load: number | null
  watts: number | null
  nominalWatts: number | null
  batteryVoltage: number | null
  inputVoltage: number | null
  inputFrequency: number | null
  transferLow: number | null
  transferHigh: number | null
  /** Minutes left when the UPS asks for the shutdown, 0 when it reports no limit. */
  reserveMinutes: number
}

export const STATE_COLORS: Record<ConsoleReading['state'], string> = {
  waiting: 'var(--nx-muted)',
  offline: 'var(--cs-red)',
  battery: 'var(--cs-amber)',
  attention: 'var(--cs-amber)',
  online: 'var(--cs-green)',
}

export const STATE_NAMES: Record<ConsoleReading['state'], string> = {
  waiting: 'Waiting',
  offline: 'No answer',
  battery: 'On battery',
  attention: 'Check',
  online: 'On mains',
}

function stateOf(status: string): ConsoleReading['state'] {
  if (!status) {
    return 'waiting'
  }
  if (isOfflineStatus(status)) {
    return 'offline'
  }
  if (status.split(/\s+/).includes('OB')) {
    return 'battery'
  }
  return isAttentionStatus(status) ? 'attention' : 'online'
}

export function readSnapshot(snapshot: Record<string, unknown>, configuredNominal: number | null): ConsoleReading {
  const status = String(snapshot.ups_status ?? snapshot.status ?? '').trim().toUpperCase()
  const state = stateOf(status)
  // The last values stay in the snapshot when the UPS stops answering.
  const value = (name: string) => (state === 'offline' ? null : asNullableNumber(snapshot[name]))

  const charge = value('battery_charge')
  const runtime = value('battery_runtime')
  const load = value('ups_load')
  const reportedNominal = value('ups_realpower_nominal') ?? configuredNominal
  const nominalWatts = reportedNominal && reportedNominal > 0 ? reportedNominal : null
  const runtimeMinutes = runtime === null ? null : runtime / 60
  const chargeLow = value('battery_charge_low')
  const reserveByCharge = runtimeMinutes && charge && chargeLow ? (runtimeMinutes * chargeLow) / charge : 0

  return {
    state,
    statusText: state === 'waiting' || state === 'offline' ? STATE_NAMES[state] : formatUpsStatus(status),
    charge,
    runtimeMinutes,
    load,
    watts: value('ups_realpower') ?? (load !== null && nominalWatts ? (load * nominalWatts) / 100 : null),
    nominalWatts,
    batteryVoltage: value('battery_voltage'),
    inputVoltage: value('input_voltage'),
    inputFrequency: value('input_frequency'),
    transferLow: value('input_transfer_low'),
    transferHigh: value('input_transfer_high'),
    reserveMinutes: Math.min(
      runtimeMinutes ?? 0,
      Math.max((value('battery_runtime_low') ?? 0) / 60, reserveByCharge),
    ),
  }
}

/** Runtime at another load, assuming that it changes in proportion. */
export function runtimeAtPower(reading: ConsoleReading, watts: number | null): number | null {
  if (!reading.runtimeMinutes || !reading.watts || !watts || watts <= reading.watts) {
    return null
  }
  return (reading.runtimeMinutes * reading.watts) / watts
}
