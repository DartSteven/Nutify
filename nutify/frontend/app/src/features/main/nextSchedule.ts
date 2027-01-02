/** Find the report that is sent first. */

import { displayDateTime, displayToday } from '../../lib/utils/displayTimezone'
import type { ActiveSchedule } from './mainPageSupport'

const MINUTES_PER_DAY = 1440

function minutesUntil(schedule: ActiveSchedule, weekday: number, minuteOfDay: number): number {
  const [hours, minutes] = schedule.time.split(':').map(Number)
  const wait = hours * 60 + minutes - minuteOfDay
  const days = schedule.days.length > 0 ? schedule.days : [0, 1, 2, 3, 4, 5, 6]
  return Math.min(...days.map((day) => {
    const ahead = ((day - weekday + 7) % 7) * MINUTES_PER_DAY + wait
    return ahead > 0 ? ahead : ahead + 7 * MINUTES_PER_DAY
  }))
}

/** Return the schedule that runs next; weekday 0 is Sunday, no days means every day. */
export function nextSchedule(
  schedules: ActiveSchedule[],
  weekday = displayToday().getDay(),
  time = displayDateTime().time,
): ActiveSchedule | undefined {
  const [hours, minutes] = time.split(':').map(Number)
  const waits = schedules
    .map((schedule) => ({ schedule, wait: minutesUntil(schedule, weekday, hours * 60 + minutes) }))
    .filter((item) => Number.isFinite(item.wait))
  return waits.sort((left, right) => left.wait - right.wait)[0]?.schedule
}
