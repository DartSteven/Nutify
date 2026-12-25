/** One square per day, coloured by the worst event of the day. */

import type { EventKind, Overview } from '../../lib/api/overview'

type DayState = EventKind | 'quiet' | 'unknown'

const LEGEND: Array<{ state: DayState; label: string }> = [
  { state: 'quiet', label: 'Quiet' },
  { state: 'cut', label: 'Power cut' },
  { state: 'warning', label: 'Warning' },
  { state: 'info', label: 'Other event' },
  { state: 'unknown', label: 'No data' },
]

type DayCalendarProps = {
  calendar: Overview['calendar']
  formatDay: (date: string) => string
  formatMonth: (date: string) => string
}

function calendarDays(from: string, to: string): string[] {
  const days: string[] = []
  const end = Date.parse(`${to}T00:00:00Z`)
  for (let time = Date.parse(`${from}T00:00:00Z`); time <= end; time += 86_400_000) {
    days.push(new Date(time).toISOString().slice(0, 10))
  }
  return days
}

export function DayCalendar({ calendar, formatDay, formatMonth }: DayCalendarProps) {
  const months = new Map<string, string[]>()
  for (const day of calendarDays(calendar.from, calendar.to)) {
    const month = day.slice(0, 7)
    months.set(month, [...(months.get(month) ?? []), day])
  }
  const stateOf = (day: string): DayState =>
    calendar.days[day]?.kind ?? (calendar.first_data && day >= calendar.first_data ? 'quiet' : 'unknown')

  return (
    <>
      <div className="cs-calendar" role="img" aria-label="Events of each day in the last months">
        {Array.from(months, ([month, days]) => (
          <div key={month}>
            <strong>{formatMonth(days[0])}</strong>
            <div className="cs-calendar-days">
              {days.map((day) => {
                const count = calendar.days[day]?.count ?? 0
                return (
                  <span
                    key={day}
                    className={`cs-day is-${stateOf(day)}`}
                    title={count ? `${formatDay(day)} · Events: ${count}` : formatDay(day)}
                  />
                )
              })}
            </div>
          </div>
        ))}
      </div>
      <div className="cs-legend">
        {LEGEND.map((item) => (
          <span key={item.state}>
            <span className={`cs-day is-${item.state}`} />
            <span>{item.label}</span>
          </span>
        ))}
      </div>
    </>
  )
}
