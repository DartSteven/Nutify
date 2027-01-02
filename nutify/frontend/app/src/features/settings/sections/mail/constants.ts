/**
 * Constants.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import type {
  MailFormState,
  ScheduleFormState,
} from './types'

export const DEFAULT_MAIL_FORM: MailFormState = {
  id: null,
  provider: '',
  customProviderName: '',
  smtpServer: '',
  smtpPort: '',
  username: '',
  password: '',
  fromEmail: '',
  toEmail: '',
  renderMode: 'graphic',
  useTls: false,
  useStarttls: false,
  enabled: true,
}

export const DEFAULT_SCHEDULE_FORM: ScheduleFormState = {
  editId: null,
  selectedDays: [],
  time: '',
  reports: [],
  periodType: 'yesterday',
  rangeFromDate: '',
  rangeToDate: '',
  mailConfigId: '',
  enabled: true,
}

export const REPORT_TYPE_OPTIONS = [
  { value: 'energy', label: 'Energy Report' },
  { value: 'battery', label: 'Battery Report' },
  { value: 'power', label: 'Power Report' },
  { value: 'voltage', label: 'Voltage Report' },
  { value: 'events', label: 'Events Report' },
]

export const PERIOD_TYPE_OPTIONS = [
  { value: '', label: 'Select Report Period' },
  { value: 'yesterday', label: 'Yesterday (00:00 - 24:00)' },
  { value: 'last_week', label: 'Last 7 Days' },
  { value: 'last_month', label: 'Last 30 Days' },
  { value: 'last_year', label: 'Last 12 Months' },
  { value: 'daily', label: 'Since Yesterday' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'yearly', label: 'Yearly' },
  { value: 'range', label: 'Select Range' },
]

export const SCHEDULE_DAY_OPTIONS = [
  { value: 0, label: 'Sun' },
  { value: 1, label: 'Mon' },
  { value: 2, label: 'Tue' },
  { value: 3, label: 'Wed' },
  { value: 4, label: 'Thu' },
  { value: 5, label: 'Fri' },
  { value: 6, label: 'Sat' },
]
