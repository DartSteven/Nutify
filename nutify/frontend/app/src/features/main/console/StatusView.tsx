/** Console home, version that answers how long the battery lasts and what happened lately. */

import { AreaChart, type ReferenceLine } from '../../../components/console-charts/AreaChart'
import { DayBars } from '../../../components/console-charts/DayBars'
import { DayCalendar } from '../../../components/console-charts/DayCalendar'
import { NestedRings } from '../../../components/console-charts/Rings'
import { TimeAxis } from '../../../components/console-charts/TimeAxis'
import type { Overview } from '../../../lib/api/overview'
import { FuelCard, RunwayCard } from './BatteryFuelCards'
import { ConsoleCard, ConsoleEmpty } from './ConsoleCard'
import { WeekComparisonCard } from './WeekComparisonCard'
import { extendToNow, formatDay, formatDuration, formatEnergy, formatHour, formatMoment, formatMonth, formatPower, startOfReadings } from './consoleFormat'
import { STATE_COLORS, STATE_NAMES, type ConsoleReading } from './consoleReading'
import type { ConsoleData } from './useConsoleData'
import { formatMoney } from '../../../lib/utils/amounts'

const HEADLINES: Record<ConsoleReading['state'], string> = {
  waiting: 'Waiting for the first reading',
  offline: 'The UPS does not answer',
  battery: 'On battery,',
  attention: 'On mains, check the UPS,',
  online: 'On mains,',
}

function Headline({ reading, overview }: { reading: ConsoleReading; overview: Overview }) {
  const { last_cut: cut, timezone } = overview
  const minutes = reading.runtimeMinutes
  const base = HEADLINES[reading.state]
  return (
    <div className="cs-headline">
      <h1>
        <span>{minutes === null ? base.replace(/,$/, '') : base}</span>{' '}
        {minutes !== null ? <span style={{ color: 'var(--cs-amber)' }}>{`${minutes.toFixed(0)} minutes of battery`}</span> : null}
      </h1>
      <p>
        {cut === null
          ? 'No power cut recorded in the last months.'
          : cut.seconds === null
            ? `The power cut began on ${formatMoment(cut.begin, timezone)}.`
            : `The last power cut began on ${formatMoment(cut.begin, timezone)} and lasted ${formatDuration(cut.seconds)}.`}
      </p>
    </div>
  )
}

type LevelProps = { label: string; percent: number; value: string; note: string; color: string }

function Level({ label, percent, value, note, color }: LevelProps) {
  return (
    <div className="cs-level">
      <div>
        <strong>{label}</strong>
        <strong style={{ color }}>{value}</strong>
      </div>
      <div className="cs-level-track">
        <span style={{ width: `${Math.min(100, Math.max(0, percent))}%`, background: color }} />
      </div>
      {note ? <span className="cs-note">{note}</span> : null}
    </div>
  )
}

function UpsCard({ data, overview }: { data: ConsoleData; overview: Overview }) {
  const { reading, details } = data
  const installed = details?.battery.install_date.value
  const spare = reading.load === null ? null : Math.max(0, 100 - reading.load)
  const onMains = overview.measured_seconds > 0
    ? Math.max(0, 1 - overview.cuts.seconds / overview.measured_seconds) * 100
    : null
  return (
    <ConsoleCard title="Your UPS" className="is-label">
      {reading.charge !== null ? (
        <Level
          label="Battery charge"
          percent={reading.charge}
          value={`${reading.charge.toFixed(0)}%`}
          note={installed ? `Installed ${installed}` : ''}
          color={reading.charge < 50 ? 'var(--cs-amber)' : 'var(--cs-green)'}
        />
      ) : null}
      {spare !== null ? (
        <Level
          label="Spare capacity"
          percent={spare}
          value={`${spare.toFixed(0)}%`}
          note={reading.nominalWatts && reading.watts !== null
            ? `${formatPower(Math.max(0, reading.nominalWatts - reading.watts))} free of ${formatPower(reading.nominalWatts)}`
            : ''}
          color={spare < 20 ? 'var(--cs-red)' : 'var(--cs-green)'}
        />
      ) : null}
      {onMains !== null ? (
        <Level
          label="Time on mains"
          percent={onMains}
          value={`${(onMains < 100 ? Math.min(onMains, 99.99) : 100).toFixed(onMains < 100 ? 2 : 0)}%`}
          note="Last 30 days"
          color="var(--cs-green)"
        />
      ) : null}
      <span className="cs-badge" style={{ borderColor: STATE_COLORS[reading.state], color: STATE_COLORS[reading.state] }}>
        {reading.statusText}
      </span>
    </ConsoleCard>
  )
}

function NowCard({ reading, overview }: { reading: ConsoleReading; overview: Overview }) {
  const best = Math.max((overview.best_runtime ?? 0) / 60, reading.runtimeMinutes ?? 0)
  const values = [
    { label: 'Charge', value: reading.charge, text: `${reading.charge?.toFixed(0)}%`, fraction: (reading.charge ?? 0) / 100, color: 'var(--cs-green)' },
    { label: 'Runtime', value: reading.runtimeMinutes, text: `${reading.runtimeMinutes?.toFixed(0)} min`, fraction: best ? (reading.runtimeMinutes ?? 0) / best : 0, color: 'var(--cs-amber)' },
    { label: 'Load', value: reading.load, text: `${reading.load?.toFixed(0)}%`, fraction: (reading.load ?? 0) / 100, color: 'var(--cs-blue)' },
  ].filter((item) => item.value !== null)
  return (
    <ConsoleCard title="Right now" className="is-label">
      <NestedRings rings={values} title={STATE_NAMES[reading.state]} titleColor={STATE_COLORS[reading.state]} />
      <div className="cs-now-values">
        {values.map((item) => (
          <div key={item.label}>
            <strong style={{ color: item.color }}>{item.text}</strong>
            <span className="cs-note">{item.label}</span>
          </div>
        ))}
      </div>
    </ConsoleCard>
  )
}

function EnergyCard({ overview }: { overview: Overview }) {
  const { days, today, this_week: week, cuts, currency_symbol: symbol } = overview
  const measured = days.filter((day) => day.energy_wh !== null)
  // Today is still running, so the average uses the days before it.
  const complete = days.slice(0, -1).filter((day) => day.energy_wh !== null)
  const average = complete.length
    ? complete.reduce((sum, day) => sum + (day.energy_wh ?? 0), 0) / complete.length
    : null
  const totals = [
    { label: 'Today', value: formatEnergy(today.energy_wh), note: formatMoney(today.cost, symbol) },
    { label: 'Last 7 days', value: formatEnergy(week.energy_wh), note: formatMoney(week.cost, symbol) },
    {
      label: 'Last 30 days',
      value: formatEnergy(measured.reduce((sum, day) => sum + (day.energy_wh ?? 0), 0)),
      note: formatMoney(measured.reduce((sum, day) => sum + (day.cost ?? 0), 0), symbol),
    },
    { label: 'On battery, 30 days', value: formatDuration(cuts.seconds), note: `Power cuts: ${cuts.count}` },
  ]
  return (
    <ConsoleCard title="Energy, last 30 days" note="kWh per day" link={{ to: '/energy', label: 'Open Energy' }}>
      {measured.length ? (
        <DayBars
          days={days.map((day) => ({ date: day.date, value: day.energy_wh }))}
          average={average}
          averageLabel={average === null ? '' : `Average: ${formatEnergy(average)}`}
          label="Energy per day, last 30 days"
          formatDay={formatDay}
          formatValue={formatEnergy}
        />
      ) : (
        <ConsoleEmpty text="No energy history yet" />
      )}
      <div className="cs-tiles">
        {totals.map((item) => (
          <div key={item.label} className="cs-tile is-filled">
            <span className="cs-note">{item.label}</span>
            <strong>{item.value}</strong>
            <span>{item.note}</span>
          </div>
        ))}
      </div>
    </ConsoleCard>
  )
}

function VoltageCard({ reading, overview }: { reading: ConsoleReading; overview: Overview }) {
  const { today, timezone } = overview
  const { voltage_min: lowest, voltage_max: highest } = today
  if (lowest === null || highest === null) {
    return null
  }
  const { transferLow, transferHigh } = reading
  const lines: ReferenceLine[] = [
    ...(transferHigh !== null ? [{ value: transferHigh, label: `${transferHigh.toFixed(0)} V, battery above`, color: 'var(--cs-red)' }] : []),
    ...(transferLow !== null ? [{ value: transferLow, label: `${transferLow.toFixed(0)} V, battery below`, color: 'var(--cs-red)' }] : []),
  ]
  const low = Math.min(lowest, transferLow ?? lowest)
  const high = Math.max(highest, transferHigh ?? highest)
  const margin = Math.max(2, (high - low) * 0.12)
  const points = today.series.map((point) => ({ timestamp: point.timestamp, value: point.input_voltage }))
  const now = Date.now()
  const from = startOfReadings(today.series, timezone, now)
  return (
    <ConsoleCard title="Mains voltage today" link={{ to: '/voltage', label: 'Open Voltage' }}>
      <AreaChart
        points={extendToNow(points, now)}
        from={from}
        to={now}
        low={Math.max(0, low - margin)}
        high={high + margin}
        color="var(--cs-violet)"
        label="Input voltage today between the transfer limits"
        height={170}
        lines={lines}
        formatValue={(value) => `${value.toFixed(1)} V`}
        formatTime={(timestamp) => formatHour(timestamp, timezone)}
      />
      <TimeAxis from={from} to={now} formatTime={(timestamp) => formatHour(timestamp, timezone)} />
      <div className="cs-foot">
        <span>{`Today ${lowest.toFixed(0)}–${highest.toFixed(0)} V`}</span>
        <span>{reading.inputFrequency === null ? '' : `${reading.inputFrequency.toFixed(1)} Hz`}</span>
      </div>
    </ConsoleCard>
  )
}

export function StatusView({ data, overview }: { data: ConsoleData; overview: Overview }) {
  const { reading } = data
  return (
    <>
      <Headline reading={reading} overview={overview} />
      <div className="cs-status">
        <div className="cs-column">
          <UpsCard data={data} overview={overview} />
          <NowCard reading={reading} overview={overview} />
          <FuelCard reading={reading} peakWatts={overview.peak_watts} bestRuntime={overview.best_runtime} />
        </div>
        <div className="cs-column">
          <EnergyCard overview={overview} />
          <RunwayCard reading={reading} />
          <div className="cs-row">
            <VoltageCard reading={reading} overview={overview} />
            <WeekComparisonCard overview={overview} />
          </div>
          <ConsoleCard title="Day by day" note="Last 6 months" link={{ to: '/events', label: 'Open Events' }}>
            <DayCalendar calendar={overview.calendar} formatDay={formatDay} formatMonth={formatMonth} />
          </ConsoleCard>
        </div>
      </div>
    </>
  )
}
