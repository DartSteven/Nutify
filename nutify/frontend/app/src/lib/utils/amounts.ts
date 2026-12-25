/** Texts for measured amounts, shared by the pages. */

/** Amounts below ten cents keep a third decimal, or the first hours of a day would read 0.00. */
export function formatMoney(value: number, symbol: string): string {
  return `${symbol}${value.toFixed(value > 0 && value < 0.1 ? 3 : 2)}`
}

export function formatCo2(kilograms: number): string {
  return kilograms < 0.1 ? `${(kilograms * 1000).toFixed(0)} g` : `${kilograms.toFixed(2)} kg`
}

/** Lowest and highest value of a period; the live value counts too when it is given. */
export function formatMinMax(
  stats: { min?: number; max?: number } | undefined,
  live: number | null,
  unit: string,
  divisor = 1,
): string {
  const values = [stats?.min, stats?.max, live].filter((value): value is number => typeof value === 'number' && value > 0)
  const low = values.length ? Math.min(...values) : 0
  const high = values.length ? Math.max(...values) : 0
  return `Min ${(low / divisor).toFixed(1)}${unit} | Max ${(high / divisor).toFixed(1)}${unit}`
}
