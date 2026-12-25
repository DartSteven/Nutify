/** Battery facts: chemistry, dates, charger and last self-test. */

import type { DeviceDetails, DeviceFact } from '../../lib/api/device'
import { describeAge, describeSelfTest } from './deviceFormat'
import { ProfileEditor } from './ProfileEditor'

const BATTERY_TYPES = [
  'Lead Acid (VRLA)',
  'Lead Acid (AGM)',
  'Lead Acid (Gel)',
  'Lithium-ion',
  'LiFePO4 (LFP)',
  'NMC',
  'LCO',
  'NCA',
  'NiMH',
  'NiCd',
]

function factText(fact: DeviceFact): string {
  return fact.value || 'Unknown'
}

function dateText(fact: DeviceFact): string {
  const age = describeAge(fact.value)
  return age ? `${fact.value} (${age})` : factText(fact)
}

export function BatteryDetailsPanel({ details, targetId }: { details: DeviceDetails; targetId: number | null }) {
  const { battery, profile } = details
  const rows: Array<{ label: string; value: string; fact?: DeviceFact }> = [
    { label: 'Type', value: factText(battery.type), fact: battery.type },
    { label: 'Installation Date', value: dateText(battery.install_date), fact: battery.install_date },
    { label: 'Manufacture Date', value: dateText(battery.mfr_date), fact: battery.mfr_date },
    { label: 'Charger Type', value: battery.charger_type },
    { label: 'Charger Status', value: battery.charger_status },
    { label: 'Battery Condition', value: battery.status },
    { label: 'Battery Packs', value: battery.packs },
    { label: 'Failed Packs', value: battery.packs_bad },
    { label: 'Last Self-Test', value: describeSelfTest(details) },
  ].filter((row) => row.value)

  return (
    <article className="chart_card">
      <div className="chart_header">
        <h2>Battery Details</h2>
        <p className="chart_subtitle">Battery life cycle, charger and self-test</p>
      </div>
      <div className="stat-rows">
        {rows.map((row) => (
          <div key={row.label} className="stat-row">
            <span className="stat-row-label">{row.label}</span>
            <span className="stat-row-value">
              {row.value}
              {row.fact?.source === 'user' ? <span className="stat-detail"> (entered by you)</span> : null}
            </span>
          </div>
        ))}
      </div>
      <ProfileEditor
        targetId={targetId}
        profile={profile}
        fields={[
          { name: 'battery_type', label: 'Type', kind: 'text', reported: battery.type.reported, suggestions: BATTERY_TYPES },
          { name: 'battery_install_date', label: 'Installation Date', kind: 'date', reported: battery.install_date.reported },
          { name: 'battery_mfr_date', label: 'Manufacture Date', kind: 'date', reported: battery.mfr_date.reported },
        ]}
      />
    </article>
  )
}
