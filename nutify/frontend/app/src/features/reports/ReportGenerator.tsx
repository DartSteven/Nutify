/** Creates a report for a period, shows it, or sends it by mail. */

import { useState } from 'react'

import { generateReport, sendReport } from '../../lib/api/reports'
import { displayDateTime } from '../../lib/utils/displayTimezone'
import { PERIOD_LABELS, REPORT_PRESETS, errorText, rangeForPreset } from './reportOptions'

export function ReportGenerator({ targetId }: { targetId: number | null }) {
  const [fromDate, setFromDate] = useState(() => displayDateTime().date)
  const [toDate, setToDate] = useState(() => displayDateTime().date)
  const [reportType, setReportType] = useState('custom')
  const [recipientList, setRecipientList] = useState('')
  const [reportHtml, setReportHtml] = useState('')
  const [message, setMessage] = useState('')
  const [pending, setPending] = useState<'generate' | 'send' | null>(null)

  const recipients = recipientList.split(',').map((item) => item.trim()).filter(Boolean)
  const hasValidPeriod = Boolean(fromDate && toDate && fromDate <= toDate)
  // Without an offset the server reads the times in the zone of the UPS.
  const request = {
    from_date: `${fromDate}T00:00:00`,
    to_date: `${toDate}T23:59:59`,
    report_type: reportType,
  }

  const choosePreset = (preset: string) => {
    const range = rangeForPreset(preset)
    if (range) {
      setReportType(preset)
      setFromDate(range.from)
      setToDate(range.to)
    }
  }
  const chooseDate = (setDate: (date: string) => void, date: string) => {
    setReportType('custom')
    setDate(date)
  }

  const generate = async () => {
    setPending('generate')
    setMessage('')
    try {
      const payload = await generateReport(request, targetId)
      setReportHtml(String(payload.html ?? ''))
      setMessage('Report generated successfully.')
    } catch (error: unknown) {
      setReportHtml('')
      setMessage(errorText(error, 'Failed to generate report'))
    } finally {
      setPending(null)
    }
  }

  const send = async () => {
    setPending('send')
    setMessage('')
    try {
      await sendReport({ ...request, recipients }, targetId)
      setMessage('Report sent successfully.')
    } catch (error: unknown) {
      setMessage(errorText(error, 'Failed to send report'))
    } finally {
      setPending(null)
    }
  }

  return (
    <article className="card-base card_stack">
      <h2>Generate or Send Report</h2>
      <div className="report_presets">
        {REPORT_PRESETS.map((preset) => (
          <button
            key={preset}
            type="button"
            className={`tariff_choice ${reportType === preset ? 'is-selected' : ''}`.trim()}
            aria-pressed={reportType === preset}
            onClick={() => choosePreset(preset)}
          >
            {PERIOD_LABELS[preset]}
          </button>
        ))}
      </div>
      <div className="field_grid">
        <label className="field-group">
          <span className="field-label">From date</span>
          <input className="input-base" type="date" value={fromDate} max={toDate} onChange={(event) => chooseDate(setFromDate, event.target.value)} />
        </label>
        <label className="field-group">
          <span className="field-label">To date</span>
          <input className="input-base" type="date" value={toDate} min={fromDate} onChange={(event) => chooseDate(setToDate, event.target.value)} />
        </label>
        <label className="field-group is-wide">
          <span className="field-label">Recipients (comma separated)</span>
          <input
            className="input-base"
            value={recipientList}
            onChange={(event) => setRecipientList(event.target.value)}
            placeholder="ops@example.com,alerts@example.com"
          />
        </label>
      </div>
      <div className="action_row">
        <button className="btn-primary" type="button" disabled={pending !== null || !hasValidPeriod} onClick={() => void generate()}>
          {pending === 'generate' ? 'Generating...' : 'Generate Preview'}
        </button>
        <button className="btn-primary" type="button" disabled={pending !== null || !hasValidPeriod || !recipients.length} onClick={() => void send()}>
          {pending === 'send' ? 'Sending...' : 'Send Report'}
        </button>
        {message ? <span role="status">{message}</span> : null}
      </div>
      {reportHtml ? <iframe className="report_preview" title="Report preview" sandbox="allow-same-origin" srcDoc={reportHtml} /> : null}
    </article>
  )
}
