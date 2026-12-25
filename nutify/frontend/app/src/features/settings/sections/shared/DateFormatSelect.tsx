/** Format of the date in the top bar. Stored in the browser in use. */

import { useState } from 'react'

import { formatDate } from '../../../../lib/utils/formatters'
import {
  DATE_FORMATS,
  getDateFormatPreference,
  setDateFormatPreference,
  type DateFormatPreference,
} from '../../../../lib/utils/timePreferences'
import { useAppStore } from '../../../../store/appStore'

export function DateFormatSelect({ id }: { id: string }) {
  const timezone = useAppStore((state) => state.bootstrap?.timezone ?? 'UTC')
  const [value, setValue] = useState<DateFormatPreference>(getDateFormatPreference)
  const [now] = useState(() => Date.now())

  return (
    <div>
      <label className="options_form_label" htmlFor={id}>Date in the top bar</label>
      <select
        id={id}
        className="options_input"
        value={value}
        onChange={(event) => {
          const next = event.target.value as DateFormatPreference
          setDateFormatPreference(next)
          setValue(next)
        }}
      >
        {DATE_FORMATS.map((format) => (
          <option key={format} value={format}>
            {format === 'none' ? 'Hidden' : formatDate(now, timezone, format)}
          </option>
        ))}
      </select>
    </div>
  )
}
