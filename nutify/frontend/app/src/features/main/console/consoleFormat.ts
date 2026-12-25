/** Texts for the values on the console home. */

const HOUR_MS = 3_600_000
const SLOT_MS = HOUR_MS / 6

/** Language of the interface, for the names of days and months. */
function interfaceLanguage(): string | undefined {
  return document.documentElement.lang || undefined
}

/** Price of one kWh with the decimals that were entered, two at least. */
export function formatRate(price: number, symbol: string): string {
  const decimals = String(Number(price.toFixed(5))).split('.')[1]?.length ?? 0
  return `${symbol}${price.toFixed(Math.max(2, decimals))}`
}

export function formatEnergy(wattHours: number): string {
  return `${(wattHours / 1000).toFixed(wattHours < 1000 ? 3 : 2)} kWh`
}

export function formatPower(watts: number | null): string {
  if (watts === null) {
    return '–'
  }
  return watts >= 1000 ? `${(watts / 1000).toFixed(2)} kW` : `${watts.toFixed(0)} W`
}

export function formatDuration(seconds: number): string {
  if (seconds < 90) {
    return `${Math.round(seconds)} s`
  }
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) {
    return `${minutes} min`
  }
  const hours = Math.floor(minutes / 60)
  if (hours < 48) {
    return minutes % 60 ? `${hours} h ${minutes % 60} min` : `${hours} h`
  }
  return `${Math.floor(hours / 24)} d ${hours % 24} h`
}

/** Calendar day such as 24/12. The text carries no time, so UTC keeps it unchanged. */
export function formatDay(date: string): string {
  return new Intl.DateTimeFormat(undefined, { day: '2-digit', month: '2-digit', timeZone: 'UTC' })
    .format(new Date(`${date}T00:00:00Z`))
}

export function formatWeekday(date: string): string {
  return new Intl.DateTimeFormat(interfaceLanguage(), { weekday: 'short', timeZone: 'UTC' })
    .format(new Date(`${date}T00:00:00Z`))
}

export function formatMonth(date: string): string {
  return new Intl.DateTimeFormat(interfaceLanguage(), { month: 'short', timeZone: 'UTC' })
    .format(new Date(`${date}T00:00:00Z`))
}

export function formatHour(timestamp: number, timezone: string): string {
  return new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: timezone })
    .format(new Date(timestamp))
}

/** Local midnight before a moment. */
function startOfToday(timezone: string, now: number): number {
  const [hours, minutes] = formatHour(now, timezone).split(':').map(Number)
  const minute = Math.floor(now / 60_000) * 60_000
  return minute - (hours * 60 + minutes) * 60_000
}

/** Start of a chart of today: midnight, or the hour of the first reading when the history began later. */
export function startOfReadings(series: Array<{ timestamp: number }>, timezone: string, now: number): number {
  const midnight = startOfToday(timezone, now)
  const first = series[0]?.timestamp ?? midnight
  const hours = Math.floor((first - midnight) / HOUR_MS)
  const recent = Math.floor((now - HOUR_MS / 2) / SLOT_MS) * SLOT_MS
  return Math.max(midnight, Math.min(midnight + hours * HOUR_MS, recent))
}

/** A reading stands for the slot that starts at its time, so the last one reaches into the running slot. */
export function extendToNow<Point extends { timestamp: number }>(points: Point[], now: number): Point[] {
  const last = points.at(-1)
  return last ? [...points, { ...last, timestamp: Math.min(now, last.timestamp + SLOT_MS) }] : points
}

export function formatMoment(value: string, timezone: string): string {
  return new Intl.DateTimeFormat(undefined, {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone: timezone,
  }).format(new Date(value))
}

/** Round limit above a value for the top of a chart. */
export function chartTop(value: number): number {
  if (value <= 0) {
    return 1
  }
  const unit = 10 ** Math.floor(Math.log10(value))
  return ([1, 1.5, 2, 3, 4, 5, 6, 8].find((factor) => factor * unit >= value) ?? 10) * unit
}
