/** Times below a chart that runs from one moment to now. */

type TimeAxisProps = {
  from: number
  to: number
  formatTime: (timestamp: number) => string
}

const HOUR_MS = 3_600_000

export function TimeAxis({ from, to, formatTime }: TimeAxisProps) {
  const span = to - from
  const step = ([1 / 6, 1 / 2, 1, 2, 3].find((hours) => span / (hours * HOUR_MS) <= 6) ?? 4) * HOUR_MS
  // A tick next to the end would touch its label.
  const ticks = Array.from({ length: Math.floor(span / step) + 1 }, (_, index) => from + index * step)
    .filter((tick) => (to - tick) / span > 0.07)
  return (
    <div className="cs-ticks">
      {ticks.map((tick) => (
        <span key={tick} style={{ left: `${((tick - from) / span) * 100}%` }}>{formatTime(tick)}</span>
      ))}
      <span className="is-last">Now</span>
    </div>
  )
}
