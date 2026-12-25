/** Progress rings, single with a value inside or nested around a status. */

type RingArcProps = {
  center: number
  radius: number
  fraction: number
  color: string
}

function RingArc({ center, radius, fraction, color }: RingArcProps) {
  const length = 2 * Math.PI * radius
  const filled = Math.min(1, Math.max(0, fraction)) * length
  const circle = { cx: center, cy: center, r: radius, fill: 'none', strokeWidth: 12 }
  return (
    <>
      <circle {...circle} stroke="var(--cs-track)" />
      {filled > 0 ? (
        <circle
          {...circle}
          stroke={color}
          strokeLinecap="round"
          strokeDasharray={`${filled.toFixed(1)} ${length.toFixed(1)}`}
          transform={`rotate(-90 ${center} ${center})`}
        />
      ) : null}
    </>
  )
}

type RingProps = {
  fraction: number
  color: string
  value: string
  caption: string
}

export function Ring({ fraction, color, value, caption }: RingProps) {
  return (
    <figure className="cs-ring">
      <svg viewBox="0 0 120 120" aria-hidden="true">
        <RingArc center={60} radius={54} fraction={fraction} color={color} />
        <text className="cs-ring-value" x="60" y="67" textAnchor="middle">{value}</text>
      </svg>
      <figcaption>
        <span className="sr-only">{value}</span> {caption}
      </figcaption>
    </figure>
  )
}

type NestedRingsProps = {
  rings: Array<{ fraction: number; color: string }>
  title: string
  titleColor: string
}

export function NestedRings({ rings, title, titleColor }: NestedRingsProps) {
  return (
    <svg className="cs-nested-rings" viewBox="0 0 200 200" aria-hidden="true">
      {rings.map((ring, index) => (
        <RingArc key={ring.color} center={100} radius={92 - index * 16} fraction={ring.fraction} color={ring.color} />
      ))}
      <text className="cs-nested-title" x="100" y="105" textAnchor="middle" fill={titleColor}>{title}</text>
    </svg>
  )
}
