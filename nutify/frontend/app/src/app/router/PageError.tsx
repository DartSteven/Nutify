import { useEffect } from 'react'
import { useRouteError } from 'react-router-dom'

/** Shown instead of a page that failed while it was drawn. */
export function PageError() {
  const error = useRouteError()

  useEffect(() => console.error('Page failed', error), [error])

  return (
    <section className="page_error" role="alert">
      <h1>This page could not be shown</h1>
      <p>Reload it. If it happens again, the browser console has the details.</p>
      <button type="button" className="btn-primary" onClick={() => window.location.reload()}>Reload</button>
    </section>
  )
}
