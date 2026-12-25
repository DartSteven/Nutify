/** One bar per day with the average as a line. */

type DayBarsProps = {
  days: Array<{ date: string; value: number | null }>
  average: number | null
  averageLabel: string
  label: string
  formatDay: (date: string) => string
  formatValue: (value: number) => string
}

const LABEL_EVERY = 6
// A history shorter than this still shows a whole week.
const MIN_DAYS = 7

export function DayBars({ days: allDays, average, averageLabel, label, formatDay, formatValue }: DayBarsProps) {
  const firstMeasured = allDays.findIndex((day) => day.value !== null)
  const days = allDays.slice(Math.max(0, Math.min(firstMeasured, allDays.length - MIN_DAYS)))
  const labelEvery = days.length > 14 ? LABEL_EVERY : 1
  const highest = Math.max(...days.map((day) => day.value ?? 0), average ?? 0) * 1.2 || 1
  return (
    <div>
      <div className="cs-day-bars" role="img" aria-label={label}>
        {days.map((day) => (
          <span
            key={day.date}
            className="cs-day-bar"
            title={day.value === null ? `${formatDay(day.date)} · No data` : `${formatDay(day.date)} · ${formatValue(day.value)}`}
          >
            <span style={{ height: `${((day.value ?? 0) / highest) * 100}%` }} />
          </span>
        ))}
        {average !== null ? (
          <>
            <span className="cs-day-average" style={{ bottom: `${(average / highest) * 100}%` }} />
            <span className="cs-day-average-label">{averageLabel}</span>
          </>
        ) : null}
      </div>
      <div className="cs-day-labels">
        {days.map((day, index) => (
          <span key={day.date}>
            {(days.length - 1 - index) % labelEvery === 0 ? <span>{formatDay(day.date)}</span> : null}
          </span>
        ))}
      </div>
    </div>
  )
}
