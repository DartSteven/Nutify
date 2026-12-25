/** Average load per day and two-hour slot. */

type LoadHeatmapProps = {
  days: Array<{ date: string; hours: Array<number | null> }>
  formatDay: (date: string) => string
}

const SLOT_HOURS = 2

function average(values: Array<number | null>): number | null {
  const known = values.filter((value): value is number => value !== null)
  return known.length ? known.reduce((sum, value) => sum + value, 0) / known.length : null
}

export function LoadHeatmap({ days, formatDay }: LoadHeatmapProps) {
  const slots = Array.from({ length: 24 / SLOT_HOURS }, (_, index) => index * SLOT_HOURS)
  const rows = days.map((day) => ({
    date: day.date,
    cells: slots.map((hour) => average(day.hours.slice(hour, hour + SLOT_HOURS))),
  }))
  const known = rows.flatMap((row) => row.cells).filter((value): value is number => value !== null)
  const low = Math.min(...known)
  const range = Math.max(...known) - low

  return (
    <div className="cs-heatmap" role="img" aria-label="Average load per day and time of day">
      <span />
      {slots.map((hour) => (
        <span key={hour} className="cs-heatmap-hour">{String(hour).padStart(2, '0')}</span>
      ))}
      {rows.map((row) => (
        <div key={row.date} className="cs-heatmap-row">
          <span className="cs-heatmap-day">{formatDay(row.date)}</span>
          {row.cells.map((value, index) => (
            <span
              key={slots[index]}
              className={`cs-heatmap-cell ${value === null ? 'is-empty' : ''}`}
              style={value === null ? undefined : { opacity: 0.2 + (range > 0 ? (value - low) / range : 0.5) * 0.8 }}
              title={value === null
                ? undefined
                : `${formatDay(row.date)} ${String(slots[index]).padStart(2, '0')}:00 · ${value.toFixed(0)}%`}
            />
          ))}
        </div>
      ))}
    </div>
  )
}
