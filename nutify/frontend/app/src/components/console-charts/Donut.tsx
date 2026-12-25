/** Ring divided into shares with the total inside. */

type DonutProps = {
  shares: Array<{ value: number; color: string }>
  total: string
  caption: string
  label: string
}

export function Donut({ shares, total, caption, label }: DonutProps) {
  const sum = shares.reduce((current, share) => current + share.value, 0)
  const stops = shares.map((share, index) => {
    const before = shares.slice(0, index).reduce((current, item) => current + item.value, 0)
    return `${share.color} ${(before / sum) * 360}deg ${((before + share.value) / sum) * 360}deg`
  })
  return (
    <div
      className="cs-donut"
      role="img"
      aria-label={label}
      style={{ background: sum > 0 ? `conic-gradient(${stops.join(', ')})` : 'var(--cs-track)' }}
    >
      <div>
        <strong>{total}</strong>
        <span>{caption}</span>
      </div>
    </div>
  )
}
