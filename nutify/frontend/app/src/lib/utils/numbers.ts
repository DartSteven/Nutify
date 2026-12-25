/** The number in a reading, or null when the UPS did not report one. */
export function asNullableNumber(value: unknown): number | null {
  if (typeof value !== 'number' && (typeof value !== 'string' || value.trim() === '')) {
    return null
  }
  const numeric = Number(value)
  return Number.isFinite(numeric) ? numeric : null
}

export function asNumber(value: unknown, fallback = 0): number {
  return asNullableNumber(value) ?? fallback
}
