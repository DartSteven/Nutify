/** Match the samples of two readings by time. */

import type { Point } from '../../lib/utils/measures'

const DEFAULT_TOLERANCE_MS = 60_000

/**
 * Return a function that gives the sample nearest to a moment, or null when the
 * reading has none within its usual distance between samples.
 */
export function valueReader(series: Point[]): (timestamp: number) => number | null {
  const points = [...series].sort((a, b) => a.timestamp - b.timestamp)
  const gaps = points.slice(1).map((point, index) => point.timestamp - points[index].timestamp).sort((a, b) => a - b)
  const tolerance = gaps.length ? gaps[Math.floor(gaps.length / 2)] : DEFAULT_TOLERANCE_MS
  return (timestamp) => {
    let low = 0
    let high = points.length
    while (low < high) {
      const middle = (low + high) >> 1
      if (points[middle].timestamp < timestamp) {
        low = middle + 1
      } else {
        high = middle
      }
    }
    const near = [points[low - 1], points[low]]
      .filter((point): point is Point => point !== undefined)
      .sort((a, b) => Math.abs(a.timestamp - timestamp) - Math.abs(b.timestamp - timestamp))[0]
    return near && Math.abs(near.timestamp - timestamp) <= tolerance ? near.value : null
  }
}
