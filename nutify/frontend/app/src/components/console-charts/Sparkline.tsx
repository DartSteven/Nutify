/** Small trend line for a value tile. */

type SparklineProps = {
  values: Array<number | null>
  color: string
  label: string
}

const WIDTH = 120
const HEIGHT = 32

export function Sparkline({ values, color, label }: SparklineProps) {
  const known = values.filter((value): value is number => value !== null)
  if (known.length < 3) {
    return null
  }
  const lowest = Math.min(...known)
  const highest = Math.max(...known)
  // A change of a few percent stays a small step instead of filling the whole height.
  const range = Math.max(highest - lowest, Math.abs(highest) * 0.2)
  const low = (highest + lowest - range) / 2
  const points = known.map((value, index) => ({
    x: (index * WIDTH) / (known.length - 1),
    // A flat line runs through the middle.
    y: range === 0 ? HEIGHT / 2 : HEIGHT - 4 - ((value - low) / range) * (HEIGHT - 8),
  }))
  const last = points[points.length - 1]

  return (
    <svg className="cs-sparkline" viewBox={`-2 0 ${WIDTH + 6} ${HEIGHT}`} role="img" aria-label={label}>
      <polyline
        points={points.map((point) => `${point.x.toFixed(1)},${point.y.toFixed(1)}`).join(' ')}
        fill="none"
        stroke={color}
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <circle cx={last.x} cy={last.y} r="3" fill={color} />
    </svg>
  )
}
