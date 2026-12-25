/** Reports that are sent by mail on chosen days. */

import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import { Choices } from '../../components/Choices'
import {
  createReportSchedule,
  deleteReportSchedule,
  listReportSchedules,
  testReportSchedule,
  type SaveScheduleInput,
} from '../../lib/api/reports'
import { getMailConfigs } from '../../lib/api/settings'
import { displayDateTime } from '../../lib/utils/displayTimezone'
import { MODULE_LABELS, PERIOD_LABELS, SCHEDULE_DAYS, SCHEDULE_PERIODS, errorText, scheduleDayName } from './reportOptions'

type ScheduleRow = { id: number; time: string; days: string; reports: string; period: string; enabled: boolean }

function dataRows(payload: unknown): Array<Record<string, unknown>> {
  const data = (payload as { data?: unknown } | undefined)?.data
  return Array.isArray(data) ? data : []
}

function parseSchedule(row: Record<string, unknown>): ScheduleRow {
  return {
    id: Number(row.id ?? 0),
    time: String(row.time ?? ''),
    days: String(row.days ?? '*'),
    reports: String(row.reports ?? ''),
    period: String(row.period_type ?? 'yesterday'),
    enabled: Boolean(row.enabled),
  }
}

function mailLabel(row: Record<string, unknown>): string {
  const label = [row.to_email, row.from_email, row.username, row.smtp_server].find((value) => String(value ?? '').trim())
  return `${String(row.id ?? '')} - ${String(label ?? '')}`
}

function describeDays(days: string): string {
  const numbers = days.split(',').map((day) => day.trim()).filter((day) => /^[0-6]$/.test(day)).map(Number)
  return numbers.length ? numbers.map(scheduleDayName).join(', ') : 'Every day'
}

export function ReportSchedules({ targetId }: { targetId: number | null }) {
  const [reports, setReports] = useState(['energy'])
  const [time, setTime] = useState('08:00')
  const [days, setDays] = useState([1, 2, 3, 4, 5])
  const [period, setPeriod] = useState('yesterday')
  const [fromDate, setFromDate] = useState(() => displayDateTime().date)
  const [toDate, setToDate] = useState(() => displayDateTime().date)
  const [mailConfigId, setMailConfigId] = useState(0)
  const [enabled, setEnabled] = useState(true)
  const [message, setMessage] = useState('')
  const [pending, setPending] = useState(false)

  const { data: schedulePayload, refetch } = useQuery({
    queryKey: ['reports', 'schedules', targetId],
    queryFn: () => listReportSchedules(targetId),
    refetchInterval: 20_000,
  })
  const { data: mailPayload } = useQuery({
    queryKey: ['reports', 'mail-configs', targetId],
    queryFn: () => getMailConfigs(targetId),
    refetchInterval: 30_000,
  })
  const schedules = useMemo(() => dataRows(schedulePayload).map(parseSchedule), [schedulePayload])
  const mailConfigs = useMemo(
    () => dataRows(mailPayload).map((row) => ({ id: Number(row.id ?? 0), label: mailLabel(row) })),
    [mailPayload],
  )

  const input: SaveScheduleInput = {
    reports,
    period_type: period,
    days,
    time,
    mail_config_id: mailConfigId,
    enabled,
    ...(period === 'range' ? { from_date: fromDate, to_date: toDate } : {}),
  }
  const isIncomplete = !mailConfigId || !reports.length || !time || (period === 'range' && !(fromDate && toDate))

  const run = async (action: () => Promise<unknown>, done: string, failed: string) => {
    setPending(true)
    setMessage('')
    try {
      await action()
      setMessage(done)
      await refetch()
    } catch (error: unknown) {
      setMessage(errorText(error, failed))
    } finally {
      setPending(false)
    }
  }

  return (
    <article className="card-base card_stack">
      <h2>Schedule Reports</h2>
      {mailPayload && !mailConfigs.length ? (
        <p className="report_hint">Add a mail configuration in System to send reports.</p>
      ) : null}
      <Choices
        label="Report modules"
        values={reports}
        all={Object.keys(MODULE_LABELS)}
        nameOf={(module) => MODULE_LABELS[module]}
        onChange={setReports}
        emptyText="Choose at least one"
      />
      <Choices label="Weekdays" values={days} all={SCHEDULE_DAYS} nameOf={scheduleDayName} onChange={setDays} emptyText="Every day" />
      <div className="field_grid">
        <label className="field-group">
          <span className="field-label">Schedule time</span>
          <input className="input-base" type="time" value={time} onChange={(event) => setTime(event.target.value)} />
        </label>
        <label className="field-group">
          <span className="field-label">Period type</span>
          <select className="input-base" value={period} onChange={(event) => setPeriod(event.target.value)}>
            {SCHEDULE_PERIODS.map((value) => <option key={value} value={value}>{PERIOD_LABELS[value]}</option>)}
          </select>
        </label>
        {period === 'range' ? (
          <>
            <label className="field-group">
              <span className="field-label">From date</span>
              <input className="input-base" type="date" value={fromDate} max={toDate} onChange={(event) => setFromDate(event.target.value)} />
            </label>
            <label className="field-group">
              <span className="field-label">To date</span>
              <input className="input-base" type="date" value={toDate} min={fromDate} onChange={(event) => setToDate(event.target.value)} />
            </label>
          </>
        ) : null}
        <label className="field-group">
          <span className="field-label">Mail config</span>
          <select className="input-base" value={mailConfigId || ''} onChange={(event) => setMailConfigId(Number(event.target.value))}>
            <option value="">Select mail config</option>
            {mailConfigs.map((config) => <option key={config.id} value={config.id}>{config.label}</option>)}
          </select>
        </label>
        <label className="field-group">
          <span className="field-label">Status</span>
          <select className="input-base" value={String(enabled)} onChange={(event) => setEnabled(event.target.value === 'true')}>
            <option value="true">Enabled</option>
            <option value="false">Disabled</option>
          </select>
        </label>
      </div>
      <div className="action_row">
        <button
          className="btn-primary"
          type="button"
          disabled={pending || isIncomplete}
          onClick={() => void run(() => createReportSchedule(input, targetId), 'Schedule created successfully.', 'Failed to create schedule')}
        >
          Create Schedule
        </button>
        <button
          className="btn-primary"
          type="button"
          disabled={pending || isIncomplete}
          onClick={() => void run(() => testReportSchedule(input, targetId), 'Test schedule sent successfully.', 'Failed to test schedule')}
        >
          Test Schedule
        </button>
        {message ? <span role="status">{message}</span> : null}
      </div>
      <div className="report_table">
        <table className="events_table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Days</th>
              <th>Reports</th>
              <th>Period</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {schedules.map((schedule) => (
              <tr key={schedule.id}>
                <td>{schedule.time}</td>
                <td>{describeDays(schedule.days)}</td>
                <td>{schedule.reports.split(',').map((module) => MODULE_LABELS[module.trim()] ?? module).join(', ')}</td>
                <td>{PERIOD_LABELS[schedule.period] ?? schedule.period}</td>
                <td>{schedule.enabled ? 'Enabled' : 'Disabled'}</td>
                <td>
                  <button
                    className="options_btn options_btn_danger"
                    type="button"
                    disabled={pending}
                    onClick={() => void run(() => deleteReportSchedule(schedule.id, targetId), 'Schedule deleted successfully.', 'Failed to delete schedule')}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
            {schedules.length === 0 ? <tr><td className="events_empty" colSpan={6}>No schedules configured.</td></tr> : null}
          </tbody>
        </table>
      </div>
    </article>
  )
}
