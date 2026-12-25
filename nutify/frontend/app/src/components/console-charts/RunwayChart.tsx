/** Estimated battery charge over the minutes that follow a power cut. */

import { useId } from 'react'

type RunwayChartProps = {
  charge: number
  runtimeMinutes: number
  shutdownMinutes: number
  startLabel: string
}

const WIDTH = 1000
const HEIGHT = 200

function axisStep(minutes: number): number {
  return [1, 2, 5, 10, 15, 30, 60, 120, 240].find((step) => minutes / step <= 8) ?? 480
}

export function RunwayChart({ charge, runtimeMinutes, shutdownMinutes, startLabel }: RunwayChartProps) {
  const id = useId()
  const end = runtimeMinutes * 1.12
  const x = (minutes: number) => (minutes / end) * WIDTH
  const y = (percent: number) => HEIGHT - (percent / 100) * HEIGHT
  const shutdown = (x(shutdownMinutes) / WIDTH) * 100
  const step = axisStep(end)
  const ticks = Array.from({ length: Math.floor(end / step) + 1 }, (_, index) => index * step)

  return (
    <div>
      <div className="cs-runway">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          preserveAspectRatio="none"
          role="img"
          aria-label={`Estimated charge after a power cut, shutdown after ${Math.round(shutdownMinutes)} minutes`}
        >
          <defs>
            <linearGradient id={`${id}-charge`} gradientUnits="userSpaceOnUse" x1="0" x2={x(runtimeMinutes)} y1="0" y2="0">
              <stop offset="0" stopColor="var(--cs-green)" stopOpacity="0.55" />
              <stop offset="0.55" stopColor="var(--cs-green)" stopOpacity="0.45" />
              <stop offset="0.75" stopColor="var(--cs-amber)" stopOpacity="0.5" />
              <stop offset="0.95" stopColor="var(--cs-red)" stopOpacity="0.6" />
            </linearGradient>
            <pattern id={`${id}-used`} width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <line x1="0" y1="0" x2="0" y2="7" stroke="var(--nx-line-strong)" opacity="0.45" />
            </pattern>
          </defs>
          <rect x={x(shutdownMinutes)} width={WIDTH - x(shutdownMinutes)} height={HEIGHT} fill="var(--cs-red)" opacity="0.12" />
          <path d={`M0,0 H${WIDTH} V${HEIGHT} H${x(runtimeMinutes)} L0,${y(charge)} Z`} fill={`url(#${id}-used)`} />
          <path d={`M0,${y(charge)} L${x(runtimeMinutes)},${HEIGHT} H0 Z`} fill={`url(#${id}-charge)`} />
          <line
            x1="0" y1={y(charge)} x2={x(runtimeMinutes)} y2={HEIGHT}
            stroke="var(--nx-ink)" strokeWidth="2" vectorEffect="non-scaling-stroke"
          />
          <line
            x1={x(shutdownMinutes)} x2={x(shutdownMinutes)} y1="0" y2={HEIGHT}
            stroke="var(--cs-red)" strokeWidth="2" vectorEffect="non-scaling-stroke"
          />
        </svg>
        <span className="cs-runway-start">{startLabel}</span>
        <span className="cs-runway-end" style={{ right: `calc(${100 - shutdown}% + 8px)` }}>
          {`Shutdown at ${Math.round(shutdownMinutes)} min`}
        </span>
      </div>
      <div className="cs-runway-axis">
        {ticks.map((tick) => <span key={tick} style={{ left: `${(x(tick) / WIDTH) * 100}%` }}>{tick}</span>)}
      </div>
    </div>
  )
}
