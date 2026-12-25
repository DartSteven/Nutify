import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

type ConsoleCardProps = {
  title: string
  note?: string
  link?: { to: string; label: string }
  aside?: ReactNode
  className?: string
  children: ReactNode
}

export function ConsoleCard({ title, note, link, aside, className = '', children }: ConsoleCardProps) {
  return (
    <section className={`cs-card ${className}`.trim()}>
      <header>
        <h2>{title}</h2>
        {note ? <span className="cs-note">{note}</span> : null}
        {aside}
        {link ? <Link to={link.to}>{link.label}</Link> : null}
      </header>
      <div className="cs-card-body">{children}</div>
    </section>
  )
}

/** Shown in place of a chart that has nothing to draw yet. */
export function ConsoleEmpty({ text }: { text: string }) {
  return <p className="cs-empty">{text}</p>
}
