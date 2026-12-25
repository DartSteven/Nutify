/** Formatting of device facts. */

import type { DeviceDetails } from '../../lib/api/device'

export function formatDuration(totalSeconds: number): string {
  const seconds = Math.max(0, Math.round(totalSeconds))
  const days = Math.floor(seconds / 86_400)
  const hours = Math.floor((seconds % 86_400) / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (days > 0) {
    return `${days} d ${hours} h ${minutes} min`
  }
  if (hours > 0) {
    return `${hours} h ${minutes} min`
  }
  return minutes > 0 ? `${minutes} min ${seconds % 60} s` : `${seconds} s`
}

export function describeSelfTest(details: DeviceDetails | undefined): string {
  const result = details?.self_test.result
  if (!result) {
    return 'No result reported'
  }
  return details.self_test.date ? `${result} (${details.self_test.date})` : result
}

/** Age in years and months, or an empty string when the text is not an ISO-like date. */
export function describeAge(dateText: string, now = new Date()): string {
  const match = /^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$/.exec(dateText.trim())
  if (!match) {
    return ''
  }
  const [year, month, day] = match.slice(1).map(Number)
  let months = (now.getFullYear() - year) * 12 + (now.getMonth() + 1 - month)
  if (now.getDate() < day) {
    months -= 1
  }
  if (months < 0) {
    return ''
  }
  const years = Math.floor(months / 12)
  return years > 0 ? `${years} y ${months % 12} mo` : `${months} mo`
}
