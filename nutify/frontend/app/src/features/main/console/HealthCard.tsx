/** Traffic lights for the UPS, its battery and the services around it. */

import { Link } from 'react-router-dom'

import type { Overview } from '../../../lib/api/overview'
import { useAppStore } from '../../../store/appStore'
import { ConsoleCard } from './ConsoleCard'
import { formatDay } from './consoleFormat'
import { STATE_COLORS } from './consoleReading'
import { nextSchedule } from '../nextSchedule'
import type { ConsoleData } from './useConsoleData'

type HealthItem = {
  name: string
  status: string
  detail: string
  color: string
  to: string
}

const GOOD = 'var(--cs-green)'
const CHECK = 'var(--cs-amber)'
const BAD = 'var(--cs-red)'
const IDLE = 'var(--nx-muted)'

const CHANNEL_NAMES = { email: 'Mail', ntfy: 'Ntfy', telegram: 'Telegram', webhook: 'Webhook' }

function selfTestColor(result: string): string {
  if (/fail|bad|error|abort/i.test(result)) {
    return BAD
  }
  return /pass|ok|success|no error/i.test(result) ? GOOD : IDLE
}

function healthItems(data: ConsoleData, overview: Overview, server: string): HealthItem[] {
  const { reading, details, panel } = data
  const answering = reading.state !== 'offline' && reading.state !== 'waiting'
  const items: HealthItem[] = [
    { name: 'UPS', status: reading.statusText, detail: details?.battery.status ? `Battery status: ${details.battery.status}` : '', color: STATE_COLORS[reading.state], to: '/ups_info' },
    { name: 'NUT server', status: answering ? 'Connected' : 'No answer', detail: server, color: answering ? GOOD : BAD, to: '/settings?view=target' },
  ]

  if (reading.inputVoltage !== null) {
    const { inputVoltage, transferLow, transferHigh } = reading
    const outside = reading.state === 'battery'
      || (transferLow !== null && inputVoltage < transferLow)
      || (transferHigh !== null && inputVoltage > transferHigh)
    items.push({
      name: 'Mains',
      status: outside ? 'Out of range' : 'In range',
      detail: transferLow !== null && transferHigh !== null
        ? `${inputVoltage.toFixed(0)} V, limits ${transferLow.toFixed(0)}–${transferHigh.toFixed(0)} V`
        : `${inputVoltage.toFixed(0)} V`,
      color: outside ? BAD : GOOD,
      to: '/voltage',
    })
  }

  if (reading.charge !== null) {
    const replace = /replace/i.test(reading.statusText)
    const installed = details?.battery.install_date.value
    items.push({
      name: 'Battery',
      status: replace ? 'Replace' : `${reading.charge.toFixed(0)}%`,
      detail: installed ? `Installed ${installed}` : '',
      color: replace ? BAD : reading.charge < 50 ? CHECK : GOOD,
      to: '/battery',
    })
  }

  if (panel && !panel.unavailable.alerts) {
    const channels = [...new Set(panel.alerts.flatMap((alert) => alert.channels))]
    items.push({
      name: 'Notifications',
      status: channels.length ? 'On' : 'Off',
      detail: channels.map((channel) => CHANNEL_NAMES[channel]).join(' · '),
      color: channels.length ? GOOD : IDLE,
      to: '/settings?view=system',
    })
  }

  if (panel && !panel.unavailable.schedules) {
    const next = nextSchedule(panel.schedules)
    items.push({
      name: 'Reports',
      status: next ? 'Scheduled' : 'Off',
      detail: next ? `At ${next.time}` : '',
      color: next ? GOOD : IDLE,
      to: '/reports',
    })
  }

  if (details?.self_test.result) {
    items.push({
      name: 'Self test',
      status: details.self_test.result,
      detail: details.self_test.date,
      color: selfTestColor(details.self_test.result),
      to: '/upscmd',
    })
  }

  const recording = overview.today.measured_minutes > 0
  const first = overview.calendar.first_data
  items.push({
    name: 'History',
    status: recording ? 'Recording' : 'No data today',
    detail: first ? `Since ${formatDay(first)}` : '',
    color: recording ? GOOD : CHECK,
    to: '/settings?view=system',
  })
  return items
}

export function HealthCard({ data, overview }: { data: ConsoleData; overview: Overview }) {
  const target = useAppStore((state) => state.targets.find((item) => item.id === state.activeTargetId))
  const server = target ? `${target.ups_name}@${target.host}` : ''
  return (
    <ConsoleCard title="Health" link={{ to: '/settings?view=system', label: 'Open System' }}>
      <div className="cs-health">
        {healthItems(data, overview, server).map((item) => (
          <Link key={item.name} to={item.to}>
            <span className="cs-light" style={{ background: item.color }} />
            <span>
              <strong>{item.name}</strong> <strong style={{ color: item.color }}>{item.status}</strong>
              {item.detail ? <span className="cs-note">{item.detail}</span> : null}
            </span>
          </Link>
        ))}
      </div>
    </ConsoleCard>
  )
}
