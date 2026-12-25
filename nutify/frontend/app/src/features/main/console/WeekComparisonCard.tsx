/** The last seven days beside the seven before. */

import type { Overview } from '../../../lib/api/overview'
import { ConsoleCard, ConsoleEmpty } from './ConsoleCard'
import { formatEnergy, formatPower } from './consoleFormat'
import { formatMoney } from '../../../lib/utils/amounts'

export function WeekComparisonCard({ overview }: { overview: Overview }) {
  const { this_week: current, previous_week: previous, currency_symbol: symbol } = overview
  const rows = [
    { label: 'Energy', now: current.energy_wh, before: previous.energy_wh, format: formatEnergy },
    { label: 'Cost', now: current.cost, before: previous.cost, format: (value: number) => formatMoney(value, symbol) },
    { label: 'Peak', now: current.peak_watts ?? 0, before: previous.peak_watts ?? 0, format: formatPower },
    { label: 'Events', now: current.events, before: previous.events, format: String },
  ]
  return (
    <ConsoleCard title="Last 7 days and the 7 before">
      {previous.days ? (
        <>
          <div className="cs-compare">
            <span />
            <span />
            <span className="cs-note">Last 7</span>
            <span className="cs-note">Before</span>
            {rows.map((row) => {
              const highest = Math.max(row.now, row.before) || 1
              return (
                <div key={row.label} className="cs-compare-row">
                  <span>{row.label}</span>
                  <div className="cs-compare-bars">
                    <span><span style={{ width: `${(row.now / highest) * 100}%`, background: 'var(--cs-green)' }} /></span>
                    <span><span style={{ width: `${(row.before / highest) * 100}%`, background: 'var(--cs-amber)' }} /></span>
                  </div>
                  <strong>{row.format(row.now)}</strong>
                  <span>{row.format(row.before)}</span>
                </div>
              )
            })}
          </div>
          <div className="cs-foot">
            <span>{`Days with data: ${current.days} and ${previous.days}`}</span>
          </div>
        </>
      ) : (
        <ConsoleEmpty text="Available after the first week of history" />
      )}
    </ConsoleCard>
  )
}
