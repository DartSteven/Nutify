/** Cards of the UPS information page that need more than a plain variable. */

import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import type { DeviceDelay, DeviceDetails } from '../../lib/api/device'
import { describeSelfTest, formatDuration } from './deviceFormat'
import { ProfileEditor } from './ProfileEditor'

const ACTIONS: Record<string, string> = {
  shutdown: 'Shutdown',
  start: 'Start',
  reboot: 'Reboot',
}

function InfoCard({ title, icon, children }: { title: string; icon: string; children: ReactNode }) {
  return (
    <div className="stat_card ups_info_card">
      <div className="ups_info_card_header">
        <div className="ups_info_card_icon">
          <i className={`fas ${icon}`} aria-hidden="true" />
        </div>
        <h3 className="ups_info_card_title">{title}</h3>
      </div>
      {children}
    </div>
  )
}

function InfoRow({ icon, label, value, wrap = false }: { icon: string; label: string; value: string; wrap?: boolean }) {
  return (
    <li className={`ups_info_row ${wrap ? 'ups_info_row--wrap' : ''}`.trim()}>
      <span className="ups_info_row_icon" aria-hidden="true">
        <i className={`fas ${icon} fa-fw`} />
      </span>
      <span className="ups_info_row_label">{label}</span>
      <span className="ups_info_row_value" title={value}>{value}</span>
    </li>
  )
}

function delayLabel(entry: DeviceDelay): string {
  const action = ACTIONS[entry.action] ?? entry.action
  return `${action} ${entry.kind === 'timer' ? 'Timer' : 'Delay'}`
}

function delayValue(entry: DeviceDelay): string {
  if (entry.kind === 'timer') {
    return entry.running ? formatDuration(entry.seconds) : 'Not running'
  }
  return entry.seconds < 0 ? 'Disabled' : formatDuration(entry.seconds)
}

export function DeviceInfoCards({ details, targetId }: { details: DeviceDetails; targetId: number | null }) {
  const { card, delays, profile, uptime_seconds: uptime } = details
  return (
    <>
      <InfoCard title="Management Card" icon="fa-network-wired">
        <ul className="ups_info_rows">
          <InfoRow icon="fa-file-alt" label="Description" value={card.description.value || 'Not reported'} wrap />
          <InfoRow icon="fa-barcode" label="Card Serial" value={card.serial.value || 'Not reported'} />
          {uptime !== null ? <InfoRow icon="fa-clock" label="Uptime" value={formatDuration(uptime)} /> : null}
          <InfoRow icon="fa-stethoscope" label="Last Self-Test" value={describeSelfTest(details)} wrap />
        </ul>
        <ProfileEditor
          targetId={targetId}
          profile={profile}
          fields={[
            { name: 'device_description', label: 'Description', kind: 'long', reported: card.description.reported },
            { name: 'card_serial', label: 'Card Serial', kind: 'text', reported: card.serial.reported },
          ]}
        />
      </InfoCard>
      {delays.length > 0 ? (
        <InfoCard title="Delays and Timers" icon="fa-hourglass-half">
          <ul className="ups_info_rows">
            {delays.map((entry) => (
              <InfoRow
                key={entry.variable}
                icon={entry.kind === 'timer' ? 'fa-stopwatch' : 'fa-hourglass-start'}
                label={delayLabel(entry)}
                value={delayValue(entry)}
              />
            ))}
          </ul>
          <Link className="options_btn" to="/upsrw">Change in UPS Variables</Link>
        </InfoCard>
      ) : null}
    </>
  )
}
