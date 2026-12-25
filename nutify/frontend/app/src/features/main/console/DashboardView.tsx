/** Console home, version with value tiles, health and charts of the day. */

import { AreaChart } from '../../../components/console-charts/AreaChart'
import { Donut } from '../../../components/console-charts/Donut'
import { LoadHeatmap } from '../../../components/console-charts/LoadHeatmap'
import { Ring } from '../../../components/console-charts/Rings'
import { Sparkline } from '../../../components/console-charts/Sparkline'
import { TimeAxis } from '../../../components/console-charts/TimeAxis'
import type { Overview, OverviewPoint } from '../../../lib/api/overview'
import { formatEventType, getAlertSeverity } from '../mainPageSupport'
import { ConsoleCard, ConsoleEmpty } from './ConsoleCard'
import { HealthCard } from './HealthCard'
import { chartTop, extendToNow, formatEnergy, formatHour, formatMoment, formatPower, formatRate, formatWeekday, startOfReadings } from './consoleFormat'
import type { ConsoleReading } from './consoleReading'
import type { ConsoleData } from './useConsoleData'
import { formatCo2, formatMoney } from '../../../lib/utils/amounts'

const BAND_COLORS = ['var(--cs-blue)', 'var(--cs-amber)', 'var(--cs-green)', 'var(--cs-violet)', 'var(--cs-teal)', 'var(--cs-red)']
const SEVERITY_COLORS: Record<string, string> = {
  critical: 'var(--cs-red)',
  warning: 'var(--cs-amber)',
  info: 'var(--cs-green)',
}

function runningTotal(series: OverviewPoint[], total: number): number[] {
  const sum = series.reduce((current, point) => current + (point.watts ?? 0), 0)
  let reached = 0
  return series.map((point) => {
    reached += point.watts ?? 0
    return sum > 0 ? (reached / sum) * total : 0
  })
}

function TodayTiles({ reading, overview }: { reading: ConsoleReading; overview: Overview }) {
  const { today, rate, currency_symbol: symbol } = overview
  const tiles = [
    {
      label: 'Power now',
      value: formatPower(reading.watts),
      note: today.peak_watts === null ? '' : `Peak today ${formatPower(today.peak_watts)}`,
      values: today.series.map((point) => point.watts),
      color: 'var(--cs-blue)',
      shown: reading.watts !== null,
    },
    {
      label: 'Battery',
      value: reading.charge === null ? '–' : `${reading.charge.toFixed(0)}%`,
      note: reading.batteryVoltage === null ? '' : `${reading.batteryVoltage.toFixed(1)} V`,
      values: today.series.map((point) => point.battery_charge),
      color: 'var(--cs-green)',
      shown: reading.charge !== null,
    },
    {
      label: 'Runtime',
      value: reading.runtimeMinutes === null ? '–' : `${reading.runtimeMinutes.toFixed(0)} min`,
      note: reading.reserveMinutes > 0 ? `Shutdown at ${reading.reserveMinutes.toFixed(0)} min left` : '',
      values: today.series.map((point) => point.battery_runtime),
      color: 'var(--cs-teal)',
      shown: reading.runtimeMinutes !== null,
    },
    {
      label: 'Input voltage',
      value: reading.inputVoltage === null ? '–' : `${reading.inputVoltage.toFixed(0)} V`,
      note: today.voltage_min === null || today.voltage_max === null
        ? ''
        : `Today ${today.voltage_min.toFixed(0)}–${today.voltage_max.toFixed(0)} V`,
      values: today.series.map((point) => point.input_voltage),
      color: 'var(--cs-violet)',
      shown: reading.inputVoltage !== null,
    },
    {
      label: 'Energy today',
      value: formatEnergy(today.energy_wh),
      note: `CO₂ ${formatCo2(today.co2_kg)}`,
      values: runningTotal(today.series, today.energy_wh),
      color: 'var(--cs-amber)',
      shown: true,
    },
    {
      label: 'Cost today',
      value: formatMoney(today.cost, symbol),
      note: `${formatRate(rate.price, symbol)}/kWh now`,
      values: runningTotal(today.series, today.cost),
      color: 'var(--cs-red)',
      shown: true,
    },
  ]

  return (
    <div className="cs-tiles">
      {tiles.filter((tile) => tile.shown).map((tile) => (
        <div key={tile.label} className="cs-tile">
          <span className="cs-note">{tile.label}</span>
          <div>
            <strong>{tile.value}</strong>
            <Sparkline values={tile.values} color={tile.color} label={`${tile.label} trend`} />
          </div>
          <span className="cs-note">{tile.note}</span>
        </div>
      ))}
    </div>
  )
}

function GlanceCard({ reading, overview }: { reading: ConsoleReading; overview: Overview }) {
  const bestRuntime = Math.max(overview.best_runtime ?? 0, (reading.runtimeMinutes ?? 0) * 60) / 60
  const onMains = overview.measured_seconds > 0
    ? Math.max(0, 1 - overview.cuts.seconds / overview.measured_seconds)
    : null
  return (
    <ConsoleCard title="At a glance">
      <div className="cs-rings">
        {reading.charge !== null ? (
          <Ring fraction={reading.charge / 100} color="var(--cs-green)" value={`${reading.charge.toFixed(0)}%`} caption="Battery charge" />
        ) : null}
        {reading.load !== null ? (
          <Ring
            fraction={reading.load / 100}
            color="var(--cs-blue)"
            value={`${reading.load.toFixed(0)}%`}
            caption={reading.nominalWatts ? `Load of ${reading.nominalWatts.toFixed(0)} W` : 'Load'}
          />
        ) : null}
        {reading.runtimeMinutes !== null && bestRuntime > 0 ? (
          <Ring
            fraction={reading.runtimeMinutes / bestRuntime}
            color="var(--cs-amber)"
            value={`${reading.runtimeMinutes.toFixed(0)} min`}
            caption={`Best in 30 days ${bestRuntime.toFixed(0)} min`}
          />
        ) : null}
        {onMains !== null ? (
          <Ring
            fraction={onMains}
            color="var(--cs-violet)"
            // A rounded 100% would hide a short power cut.
            value={`${(onMains < 1 ? Math.min(onMains * 100, 99.99) : 100).toFixed(onMains < 1 ? 2 : 0)}%`}
            caption="On mains, 30 days"
          />
        ) : null}
      </div>
    </ConsoleCard>
  )
}

function PowerCard({ overview }: { overview: Overview }) {
  const { today, timezone } = overview
  const now = Date.now()
  const top = chartTop((today.peak_watts ?? 0) * 1.05)
  const average = today.measured_minutes > 0 ? today.energy_wh / (today.measured_minutes / 60) : null
  const from = startOfReadings(today.series, timezone, now)
  return (
    <ConsoleCard title="Power today" link={{ to: '/power', label: 'Open Power' }}>
      {today.series.length ? (
        <>
          <AreaChart
            points={extendToNow(today.series.map((point) => ({ timestamp: point.timestamp, value: point.watts })), now)}
            from={from}
            to={now}
            low={0}
            high={top}
            color="var(--cs-blue)"
            label="Power today"
            height={220}
            lines={[top / 3, (top * 2) / 3].map((value) => ({ value, label: formatPower(value) }))}
            formatValue={formatPower}
            formatTime={(timestamp) => formatHour(timestamp, timezone)}
          />
          <TimeAxis from={from} to={now} formatTime={(timestamp) => formatHour(timestamp, timezone)} />
          <div className="cs-foot">
            <span>{today.peak_at === null ? '' : `Peak ${formatPower(today.peak_watts)} at ${formatHour(today.peak_at, timezone)}`}</span>
            <span>{average === null ? '' : `Average: ${formatPower(average)}`}</span>
          </div>
        </>
      ) : (
        <ConsoleEmpty text="No readings yet today" />
      )}
    </ConsoleCard>
  )
}

function CostCard({ overview }: { overview: Overview }) {
  const { today, rate, currency_symbol: symbol } = overview
  const bands = today.bands.map((band, index) => ({ ...band, color: BAND_COLORS[index % BAND_COLORS.length] }))
  const total = formatMoney(today.cost, symbol)
  return (
    <ConsoleCard title={rate.time_of_use ? 'Cost by price band' : 'Cost today'} link={{ to: '/energy', label: 'Open Energy' }}>
      <div className="cs-cost">
        <Donut
          shares={bands.map((band) => ({ value: band.cost, color: band.color }))}
          total={total}
          caption="Today"
          label={`Cost today ${total}`}
        />
        <ul>
          {bands.map((band) => (
            <li key={`${band.name}-${band.price}`}>
              <span className="cs-swatch" style={{ background: band.color }} />
              <span>
                <span>{band.name || 'Base price'}</span> <span className="cs-note">{`${formatRate(band.price, symbol)}/kWh`}</span>
              </span>
              <strong>{formatMoney(band.cost, symbol)}</strong>
            </li>
          ))}
        </ul>
      </div>
      <div className="cs-facts">
        <div>
          <span className="cs-note">Price now</span>
          <strong>{formatRate(rate.price, symbol)}</strong>
        </div>
        {rate.next ? (
          <div>
            <span className="cs-note">{`Price from ${rate.next.time}`}</span>
            <strong>{formatRate(rate.next.price, symbol)}</strong>
          </div>
        ) : null}
        <div>
          <span className="cs-note">CO₂ today</span>
          <strong>{formatCo2(today.co2_kg)}</strong>
        </div>
      </div>
    </ConsoleCard>
  )
}

function EventsCard({ data, overview }: { data: ConsoleData; overview: Overview }) {
  const events = data.panel?.events ?? []
  return (
    <ConsoleCard title="Recent events" link={{ to: '/events', label: 'Open Events' }}>
      {events.length ? (
        <ul className="cs-events">
          {events.map((event, index) => (
            <li key={`${event.event_type}-${event.timestamp_utc_begin}-${index}`}>
              <span className="cs-light" style={{ background: SEVERITY_COLORS[getAlertSeverity(event.event_type)] }} />
              <span className="cs-note">
                {event.timestamp_utc_begin ? formatMoment(event.timestamp_utc_begin, overview.timezone) : '–'}
              </span>
              <strong>{formatEventType(event.event_type)}</strong>
              <span className="cs-note">{event.acknowledged ? 'Seen' : 'New'}</span>
            </li>
          ))}
        </ul>
      ) : (
        <ConsoleEmpty text="No recent events" />
      )}
      <div className="cs-foot">
        <span>{`Events in 7 days: ${overview.this_week.events}`}</span>
        <span>{`Power cuts in 30 days: ${overview.cuts.count}`}</span>
      </div>
    </ConsoleCard>
  )
}

export function DashboardView({ data, overview }: { data: ConsoleData; overview: Overview }) {
  const hasLoad = overview.week_load.some((day) => day.hours.some((value) => value !== null))
  return (
    <>
      <ConsoleCard title="Today">
        <TodayTiles reading={data.reading} overview={overview} />
      </ConsoleCard>
      <div className="cs-row">
        <GlanceCard reading={data.reading} overview={overview} />
        <HealthCard data={data} overview={overview} />
      </div>
      <div className="cs-row is-uneven">
        <PowerCard overview={overview} />
        <CostCard overview={overview} />
      </div>
      <div className="cs-row">
        <ConsoleCard title="Load, last 7 days" link={{ to: '/power', label: 'Open Power' }}>
          {hasLoad ? <LoadHeatmap days={overview.week_load} formatDay={formatWeekday} /> : <ConsoleEmpty text="No load history yet" />}
          <div className="cs-foot">
            <span>Average of two-hour slots</span>
            <span>Stronger color, more load</span>
          </div>
        </ConsoleCard>
        <EventsCard data={data} overview={overview} />
      </div>
    </>
  )
}
