/** The time zone configured in Nutify, shared with code outside React components. */

type ChartTimeSettings = { defaultZone: unknown }

let displayTimezone = 'UTC'
let chartTimeSettings: ChartTimeSettings | null = null

/** Chart.js formats its time axes through Luxon, which uses the browser zone by default. */
export function applyTimezoneToCharts(settings: ChartTimeSettings) {
  chartTimeSettings = settings
  settings.defaultZone = displayTimezone
}

export function setDisplayTimezone(timezone: string) {
  displayTimezone = timezone
  if (chartTimeSettings) {
    chartTimeSettings.defaultZone = timezone
  }
}

/** Date (YYYY-MM-DD) and time (HH:mm) of an instant in the configured zone. */
export function displayDateTime(date = new Date()): { date: string; time: string } {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: displayTimezone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(date)
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((item) => item.type === type)?.value ?? ''
  return {
    date: `${part('year')}-${part('month')}-${part('day')}`,
    time: `${part('hour')}:${part('minute')}`,
  }
}

/** Today in the configured zone, as a date for calendar calculations. */
export function displayToday(): Date {
  const [year, month, day] = displayDateTime().date.split('-').map(Number)
  return new Date(year, month - 1, day)
}
