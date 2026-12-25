/** Filled line over time with reference lines and a readout under the pointer. */

import { useId, useState, type PointerEvent } from 'react'

export type ChartPoint = { timestamp: number; value: number | null }

export type ReferenceLine = {
  value: number
  label: string
  color?: string
}

type AreaChartProps = {
  points: ChartPoint[]
  from: number
  to: number
  low: number
  high: number
  color: string
  label: string
  height: number
  lines?: ReferenceLine[]
  formatValue: (value: number) => string
  formatTime: (timestamp: number) => string
}

const WIDTH = 1000
const HEIGHT = 200
// Neighbouring points further apart than this are shown with a gap.
const MAX_GAP_MS = 25 * 60_000

type KnownPoint = { timestamp: number; value: number }

function splitAtGaps(points: ChartPoint[]): KnownPoint[][] {
  const parts: KnownPoint[][] = []
  let previous = Number.NEGATIVE_INFINITY
  for (const { timestamp, value } of points) {
    if (value === null) {
      continue
    }
    if (timestamp - previous > MAX_GAP_MS) {
      parts.push([])
    }
    parts[parts.length - 1].push({ timestamp, value })
    previous = timestamp
  }
  return parts
}

export function AreaChart(props: AreaChartProps) {
  const { points, from, to, low, high, color, label, height, lines = [], formatValue, formatTime } = props
  const gradientId = useId()
  const [active, setActive] = useState<KnownPoint | null>(null)
  const x = (timestamp: number) => ((timestamp - from) / Math.max(1, to - from)) * WIDTH
  const y = (value: number) => HEIGHT - ((value - low) / Math.max(1e-9, high - low)) * HEIGHT
  const parts = splitAtGaps(points)

  const selectNearest = (event: PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const wanted = from + ((event.clientX - box.left) / box.width) * (to - from)
    const nearest = parts.flat().reduce<KnownPoint | null>(
      (best, point) =>
        !best || Math.abs(point.timestamp - wanted) < Math.abs(best.timestamp - wanted) ? point : best,
      null,
    )
    setActive(nearest)
  }

  const activeLeft = active ? (x(active.timestamp) / WIDTH) * 100 : 0

  return (
    <div className="cs-area" style={{ height }} onPointerMove={selectNearest} onPointerLeave={() => setActive(null)}>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" role="img" aria-label={label}>
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={color} stopOpacity="0.5" />
            <stop offset="1" stopColor={color} stopOpacity="0" />
          </linearGradient>
        </defs>
        {lines.map((line) => (
          <line
            key={line.value}
            x1="0"
            x2={WIDTH}
            y1={y(line.value)}
            y2={y(line.value)}
            stroke={line.color ?? 'var(--nx-line)'}
            strokeDasharray={line.color ? '6 5' : undefined}
            vectorEffect="non-scaling-stroke"
          />
        ))}
        {parts.map((part) => {
          const path = part.map((point) => `${x(point.timestamp).toFixed(1)},${y(point.value).toFixed(1)}`)
          const start = x(part[0].timestamp).toFixed(1)
          const end = x(part[part.length - 1].timestamp).toFixed(1)
          return (
            <g key={part[0].timestamp}>
              <path d={`M${start},${HEIGHT} L${path.join(' L')} L${end},${HEIGHT} Z`} fill={`url(#${gradientId})`} />
              <polyline points={path.join(' ')} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke" />
            </g>
          )
        })}
      </svg>
      {lines.map((line) => (
        <span
          key={line.value}
          className="cs-area-line-label"
          style={{ top: `${(y(line.value) / HEIGHT) * 100}%`, color: line.color }}
        >
          {line.label}
        </span>
      ))}
      {active ? (
        <>
          <span className="cs-area-cursor" style={{ left: `${activeLeft}%` }} />
          <span
            className="cs-area-dot"
            style={{ left: `${activeLeft}%`, top: `${(y(active.value) / HEIGHT) * 100}%`, background: color }}
          />
          <span className={`cs-area-readout ${activeLeft > 60 ? 'is-left' : ''}`} style={{ left: `${activeLeft}%` }}>
            <strong>{formatValue(active.value)}</strong> {formatTime(active.timestamp)}
          </span>
        </>
      ) : null}
    </div>
  )
}
