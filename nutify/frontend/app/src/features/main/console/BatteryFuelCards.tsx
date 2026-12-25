/** Battery time left as cells and as the charge after a power cut. */

import { RunwayChart } from '../../../components/console-charts/RunwayChart'
import { ConsoleCard, ConsoleEmpty } from './ConsoleCard'
import { formatPower } from './consoleFormat'
import { runtimeAtPower, type ConsoleReading } from './consoleReading'

const MAX_CELLS = 40

type CellsProps = { minutes: number; scale: number; cellMinutes: number; reserve: number }

function FuelCells({ minutes, scale, cellMinutes, reserve }: CellsProps) {
  const colorOf = (index: number) => {
    const reached = index * cellMinutes
    if (reached >= minutes) {
      return 'var(--cs-track)'
    }
    if (reached < reserve) {
      return 'var(--cs-red)'
    }
    return reached < reserve * 2 ? 'var(--cs-amber)' : 'var(--cs-green)'
  }
  return (
    <div className="cs-cells" aria-hidden="true">
      {Array.from({ length: Math.ceil(scale / cellMinutes) }, (_, index) => (
        <span key={index} style={{ background: colorOf(index) }} />
      ))}
    </div>
  )
}

type FuelCardProps = { reading: ConsoleReading; peakWatts: number | null; bestRuntime: number | null }

export function FuelCard({ reading, peakWatts, bestRuntime }: FuelCardProps) {
  const minutes = reading.runtimeMinutes
  if (minutes === null) {
    return null
  }
  const atPeak = runtimeAtPower(reading, peakWatts)
  const scale = Math.max(minutes, (bestRuntime ?? 0) / 60, 1)
  const cellMinutes = Math.ceil(scale / MAX_CELLS)
  const shared = { scale, cellMinutes, reserve: reading.reserveMinutes }
  return (
    <ConsoleCard title="Fuel left" className="is-label">
      <p className="cs-big">
        <strong>{minutes.toFixed(0)}</strong> <span className="cs-note">minutes at the current load</span>
      </p>
      <FuelCells minutes={minutes} {...shared} />
      {atPeak !== null ? (
        <>
          <p className="cs-big">
            <strong style={{ color: 'var(--cs-amber)' }}>{atPeak.toFixed(0)}</strong>{' '}
            <span className="cs-note">{`minutes at the 30-day peak, ${formatPower(peakWatts)}`}</span>
          </p>
          <FuelCells minutes={atPeak} {...shared} />
        </>
      ) : null}
      <p className="cs-note">
        <span>{cellMinutes === 1 ? 'One cell is one minute.' : `One cell is ${cellMinutes} minutes.`}</span>{' '}
        <span>{reading.reserveMinutes > 0 ? 'The UPS asks for the shutdown in the red cells.' : ''}</span>
      </p>
    </ConsoleCard>
  )
}

const RUNWAY_LEGEND = [
  { label: 'Safe', color: 'var(--cs-green)' },
  { label: 'Low', color: 'var(--cs-amber)' },
  { label: 'Shutdown', color: 'var(--cs-red)' },
]

export function RunwayCard({ reading }: { reading: ConsoleReading }) {
  const { charge, runtimeMinutes, reserveMinutes, watts, state } = reading
  if (charge === null || !runtimeMinutes) {
    return null
  }
  const legend = (
    <div className="cs-legend">
      {RUNWAY_LEGEND.map((item) => (
        <span key={item.label}>
          <span className="cs-swatch" style={{ background: item.color }} />
          <span>{item.label}</span>
        </span>
      ))}
    </div>
  )
  return (
    <ConsoleCard title={state === 'battery' ? 'Runway on battery' : 'Runway if the mains fails now'} aside={legend}>
      {runtimeMinutes > reserveMinutes ? (
        <RunwayChart
          charge={charge}
          runtimeMinutes={runtimeMinutes}
          shutdownMinutes={runtimeMinutes - reserveMinutes}
          startLabel={state === 'battery' ? 'Now' : 'Power cut now'}
        />
      ) : (
        <ConsoleEmpty text="The battery is already below its shutdown limit" />
      )}
      <div className="cs-foot">
        <span>{watts === null ? 'Estimated from the reported runtime' : `Estimated at the current load, ${formatPower(watts)}`}</span>
        <span>Minutes without mains</span>
      </div>
    </ConsoleCard>
  )
}
