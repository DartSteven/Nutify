/**
 * Upsinfopage.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { useEffect, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import { fetchRawJson } from '../../lib/api/raw'
import { useCacheWebSocketManager } from '../../lib/realtime/cacheWebSocketManager'
import { useAppStore } from '../../store/appStore'
import { createDefaultPeriodSelection, PeriodCompactControl, type PeriodSelection } from '../../components/PeriodToolbar'
import { deviceDetailsKey, getDeviceDetails, type TrendGroup } from '../../lib/api/device'
import { DeviceInfoCards } from '../device/DeviceInfoCards'
import { DeviceTrendsPanel } from '../device/DeviceTrendsPanel'
import { FIELD_ICONS, SECTIONS } from './catalog'
import { asRecord } from '../../lib/utils/records'
import { asNullableNumber } from '../../lib/utils/numbers'

function parseApiData(payload: unknown): Record<string, unknown> {
  const body = asRecord(payload)
  const data = asRecord(body.data)
  return data
}

function hasMeaningfulValue(value: unknown): boolean {
  return value !== undefined && value !== null && value !== 'N/A' && String(value).trim() !== ''
}

function formatUpsStatus(status: string): string {
  const states: Record<string, string> = {
    OL: 'Online',
    OB: 'On Battery',
    LB: 'Low Battery',
    HB: 'High Battery',
    RB: 'Replace Battery',
    CHRG: 'Charging',
    DISCHRG: 'Discharging',
    BYPASS: 'Bypass Mode',
    CAL: 'Calibration',
    OFF: 'Offline',
    OVER: 'Overloaded',
    TRIM: 'Trimming Voltage',
    BOOST: 'Boosting Voltage',
  }

  return status
    .split(' ')
    .map((item) => states[item] ?? item)
    .join(' + ')
}

function formatBatteryType(type: string): string {
  const batteryTypes: Record<string, string> = {
    PbAc: 'Lead Acid',
    Li: 'Lithium Ion',
    LiP: 'Lithium Polymer',
    NiCd: 'Nickel Cadmium',
    NiMH: 'Nickel Metal Hydride',
    SLA: 'Sealed Lead Acid',
    VRLA: 'Valve Regulated Lead Acid',
    AGM: 'Absorbed Glass Mat',
    Gel: 'Gel Cell',
    Flooded: 'Flooded Lead Acid',
  }
  return batteryTypes[type] ?? type
}

function formatRuntime(secondsValue: unknown): string {
  const seconds = asNullableNumber(secondsValue)
  if (seconds === null || seconds <= 0) {
    return 'Unknown'
  }

  const fullSeconds = Math.floor(seconds)
  const hours = Math.floor(fullSeconds / 3600)
  const minutes = Math.floor((fullSeconds % 3600) / 60)

  if (hours > 0) {
    return `${hours} h ${minutes} min`
  }
  return `${minutes} min`
}

/** Units of the fields that hold a measure; any other field is shown exactly as reported. */
const MEASURES: Array<[RegExp, string, number]> = [
  [/_(status|extended)$/, '', -1],
  [/voltage|_transfer_(low|high)$/, 'V', 2],
  [/current/, 'A', 2],
  [/^ups_power/, 'VA', 2],
  [/realpower_hrs$/, 'Wh', 2],
  [/realpower_days$/, 'Wh', 2],
  [/power/i, 'W', 2],
  [/temperature/, '°C', 1],
  [/frequency/, 'Hz', 2],
  [/charge|load|efficiency|humidity/, '%', 1],
]

function formatMeasure(key: string, value: unknown): string | null {
  const numeric = asNullableNumber(value)
  const [, unit, decimals] = MEASURES.find(([pattern]) => pattern.test(key)) ?? [null, '', -1]
  if (numeric === null || decimals < 0) {
    return null
  }
  return `${numeric.toLocaleString('en-US', { maximumFractionDigits: decimals })}${unit}`
}

function formatFieldValue(key: string, value: unknown, data: Record<string, unknown>): string {
  if (key === 'UPS_REALPOWER_NOMINAL') {
    const realNominal = asNullableNumber(data.ups_realpower_nominal)
    const powerNominal = asNullableNumber(data.ups_power_nominal)
    const manualNominal = asNullableNumber(data.UPS_REALPOWER_NOMINAL)
    const selected = realNominal && realNominal > 0 ? realNominal : powerNominal && powerNominal > 0 ? powerNominal : manualNominal
    if (selected !== null) {
      return `${selected.toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 2 })}W`
    }
  }

  if (key === 'ups_status') {
    return formatUpsStatus(String(value))
  }

  if (key === 'battery_type') {
    return formatBatteryType(String(value))
  }

  if (key === 'battery_runtime' || key === 'battery_runtime_low') {
    return formatRuntime(value)
  }

  return formatMeasure(key, value) ?? String(value)
}

function fieldIcon(key: string): string {
  const lowered = key.toLowerCase()
  for (const [token, icon] of Object.entries(FIELD_ICONS)) {
    if (lowered.includes(token)) {
      return icon
    }
  }
  return 'fa-circle'
}

const ENVIRONMENT_TREND_GROUPS: TrendGroup[] = ['temperature', 'humidity']

export function UpsInfoPage() {
  const timezone = useAppStore((state) => state.bootstrap?.timezone ?? 'UTC')
  const [draftPeriod, setDraftPeriod] = useState<PeriodSelection>(createDefaultPeriodSelection)
  const [period, setPeriod] = useState<PeriodSelection>(createDefaultPeriodSelection)
  const activeTargetId = useAppStore((state) => state.activeTargetId)
  const monitoringProfile = useAppStore((state) => state.bootstrap?.monitoring.monitoring_profile ?? 'single')
  const [data, setData] = useState<Record<string, unknown>>({})
  const [isLoading, setIsLoading] = useState(true)

  const { data: deviceDetails } = useQuery({
    queryKey: deviceDetailsKey(activeTargetId),
    queryFn: () => getDeviceDetails(activeTargetId),
    refetchInterval: 15_000,
  })

  useEffect(() => {
    let mounted = true

    async function loadInitialData() {
      try {
        const payload = await fetchRawJson('/api/data/all', activeTargetId)
        if (!mounted) {
          return
        }
        setData((previous) => ({ ...previous, ...parseApiData(payload) }))
      } catch {
        if (!mounted) {
          return
        }
      } finally {
        if (mounted) {
          setIsLoading(false)
        }
      }
    }

    void loadInitialData()
    return () => {
      mounted = false
    }
  }, [activeTargetId])

  useCacheWebSocketManager({
    onUpdate: (payload) => {
      setData((previous) => ({ ...previous, ...payload }))
      setIsLoading(false)
    },
    monitoringProfile,
    activeTargetId,
  })

  const cards = useMemo(() => {
    return SECTIONS.map((section) => {
      const rows = section.fields
        .map(([label, key]) => {
          let resolvedLabel = label
          if (section.title === 'UPS Power' && key === 'UPS_REALPOWER_NOMINAL') {
            const realNominal = asNullableNumber(data.ups_realpower_nominal)
            const powerNominal = asNullableNumber(data.ups_power_nominal)
            resolvedLabel = realNominal && realNominal > 0 || powerNominal && powerNominal > 0 ? 'Nominal Power' : 'Manual Nominal Power'
          }
          return [resolvedLabel, key, data[key]] as const
        })
        .filter(([, , value]) => hasMeaningfulValue(value))

      if (rows.length === 0) {
        return null
      }

      return (
        <div key={section.title} className="stat_card ups_info_card">
          <div className="ups_info_card_header">
            <div className="ups_info_card_icon">
              <i className={`fas ${section.icon}`} />
            </div>
            <h3 className="ups_info_card_title">{section.title}</h3>
          </div>
          <ul className="ups_info_rows">
            {rows.map(([label, key, value]) => (
              <li key={`${section.title}-${key}`} className="ups_info_row">
                <span className="ups_info_row_icon" aria-hidden="true">
                  <i className={`fas ${fieldIcon(key)} fa-fw`} />
                </span>
                <span className="ups_info_row_label" title={label}>
                  {label}
                </span>
                <span className="ups_info_row_value" title={formatFieldValue(key, value, data)}>
                  {formatFieldValue(key, value, data)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )
    }).filter(Boolean)
  }, [data])

  return (
    <div className="page ups_info_page">
      <div className="page_header">
        <div className="page_title">
          <h1>UPS Information</h1>
        </div>
        <div className="page_actions">
          <PeriodCompactControl
            value={draftPeriod}
            displayValue={period}
            onChange={setDraftPeriod}
            onApply={setPeriod}
          />
        </div>
      </div>

      <div className="stats_grid ups_info_grid">
        {deviceDetails ? <DeviceInfoCards details={deviceDetails} targetId={activeTargetId} /> : null}
        {cards}
        {cards.length === 0 && isLoading ? (
          <div className="stat_card ups_info_card">
            <div className="stat-content">
              <div className="stat-header">
                <span className="stat-label">Loading UPS data...</span>
              </div>
            </div>
          </div>
        ) : null}
      </div>

      <DeviceTrendsPanel groups={ENVIRONMENT_TREND_GROUPS} period={period} timezone={timezone} targetId={activeTargetId} />
    </div>
  )
}
