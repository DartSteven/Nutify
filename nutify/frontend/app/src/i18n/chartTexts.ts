/** Translates titles, series names and labels in ApexCharts options. */

import { t } from './translate'

const TEXT_KEYS = new Set(['text', 'name', 'title', 'label'])
const LIST_KEYS = new Set(['categories', 'labels'])
const RAW_KEYS = new Set(['data', 'events'])

export function translateChartTexts<T>(value: T, key = ''): T {
  if (typeof value === 'string') {
    return (TEXT_KEYS.has(key) ? t(value) : value) as T
  }
  if (Array.isArray(value)) {
    return value.map((item) =>
      typeof item === 'string' && LIST_KEYS.has(key) ? t(item) : translateChartTexts(item, key),
    ) as T
  }
  if (value && typeof value === 'object' && Object.getPrototypeOf(value) === Object.prototype) {
    return Object.fromEntries(
      Object.entries(value).map(([name, item]) => [name, RAW_KEYS.has(name) ? item : translateChartTexts(item, name)]),
    ) as T
  }
  return value
}
