/**
 * Notification delay.
 *
 * Hides outages that end before the configured number of seconds.
 */

import { useState } from 'react'

type NotificationDelayCardProps = {
  value: number
  max: number
  busy: boolean
  onSave: (seconds: number) => void
}

export function NotificationDelayCard({ value, max, busy, onSave }: NotificationDelayCardProps) {
  const [draft, setDraft] = useState(String(value))
  const seconds = Number(draft)
  const valid = draft.trim() !== '' && Number.isInteger(seconds) && seconds >= 0 && seconds <= max

  return (
    <div className="options_card mt-4">
      <div className="card_header">
        <h2>Notification Delay</h2>
        <p className="card_subtitle">
          Skip conditions that end within this time, such as a one-second power dip. The event is still recorded.
          Low battery, shutdown and forced shutdown are always sent at once.
        </p>
      </div>
      <div style={{ display: 'flex', alignItems: 'end', gap: '12px', flexWrap: 'wrap' }}>
        <div>
          <label className="options_form_label" htmlFor="notify_delay_seconds">Seconds (0 = send at once)</label>
          <input
            id="notify_delay_seconds"
            className="options_input"
            type="number"
            min={0}
            max={max}
            step={1}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
          />
        </div>
        <button
          type="button"
          className="options_btn"
          disabled={busy || !valid || seconds === value}
          onClick={() => onSave(seconds)}
        >
          Save
        </button>
      </div>
    </div>
  )
}
