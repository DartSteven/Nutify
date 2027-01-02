/**
 * Mainpaneldata.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { fetchRawJson } from '../../lib/api/raw'
import { type ActiveSchedule, type MainPanelData, type NotificationRow } from './mainPageSupport'
import { asRecord } from '../../lib/utils/records'

function parseMainPanelData(payload: {
  eventsPayload: unknown
  emailPayload: unknown
  ntfyPayload: unknown
  telegramPayload: unknown
  webhookPayload: unknown
  schedulePayload: unknown
}): Omit<MainPanelData, 'unavailable'> {
  const eventsBody = asRecord(payload.eventsPayload)
  const eventRows = Array.isArray(eventsBody.rows) ? eventsBody.rows : []
  const events = eventRows.slice(0, 5).map((row) => {
    const value = asRecord(row)
    return {
      event_type: String(value.event_type ?? 'UNKNOWN'),
      timestamp_utc_begin: value.timestamp_utc_begin ? String(value.timestamp_utc_begin) : null,
      acknowledged: Boolean(value.acknowledged),
    }
  })

  const notifications: NotificationRow[] = []

  const emailBody = asRecord(payload.emailPayload)
  const emailRows = Array.isArray(emailBody.data) ? emailBody.data : []
  for (const row of emailRows) {
    const value = asRecord(row)
    notifications.push({
      event_type: String(value.event_type ?? ''),
      enabled: Boolean(value.enabled),
      channel: 'email',
    })
  }

  const ntfyBody = asRecord(payload.ntfyPayload)
  const ntfySettings = asRecord(ntfyBody.settings)
  for (const [eventType, settingValue] of Object.entries(ntfySettings)) {
    const setting = asRecord(settingValue)
    if (setting.enabled) {
      notifications.push({
        event_type: eventType,
        enabled: true,
        channel: 'ntfy',
      })
    }
  }

  const webhookBody = asRecord(payload.webhookPayload)
  const webhookSettings = asRecord(webhookBody.settings)
  for (const [eventType, settingValue] of Object.entries(webhookSettings)) {
    const setting = asRecord(settingValue)
    if (setting.enabled) {
      notifications.push({
        event_type: eventType,
        enabled: true,
        channel: 'webhook',
      })
    }
  }

  const telegramBody = asRecord(payload.telegramPayload)
  const telegramSettings = asRecord(telegramBody.settings)
  for (const [eventType, settingValue] of Object.entries(telegramSettings)) {
    const setting = asRecord(settingValue)
    if (setting.enabled) {
      notifications.push({
        event_type: eventType,
        enabled: true,
        channel: 'telegram',
      })
    }
  }

  const grouped = new Map<string, Set<'email' | 'ntfy' | 'telegram' | 'webhook'>>()
  for (const notification of notifications) {
    if (!notification.enabled || !notification.event_type) {
      continue
    }
    const existing = grouped.get(notification.event_type) ?? new Set<'email' | 'ntfy' | 'telegram' | 'webhook'>()
    existing.add(notification.channel)
    grouped.set(notification.event_type, existing)
  }

  const alerts = Array.from(grouped.entries()).map(([eventType, channels]) => ({
    eventType,
    channels: Array.from(channels),
  }))

  const scheduleBody = asRecord(payload.schedulePayload)
  const scheduleRows = Array.isArray(scheduleBody.data) ? scheduleBody.data : []
  const schedules: ActiveSchedule[] = scheduleRows
    .map((row) => {
      const value = asRecord(row)
      const reports = Array.isArray(value.reports)
        ? value.reports.map((report) => String(report))
        : typeof value.reports === 'string'
          ? value.reports.split(',').map((report) => report.trim()).filter((report) => report.length > 0)
          : []

      const days = Array.isArray(value.days) ? value.days.map((day) => Number(day)).filter(Number.isFinite) : []

      return {
        id: Number(value.id ?? 0),
        time: String(value.time ?? ''),
        days,
        reports,
        enabled: Boolean(value.enabled),
      }
    })
    .filter((schedule) => schedule.enabled)

  return { events, alerts, schedules }
}

export async function loadMainPanelData(targetId: number | null): Promise<MainPanelData> {
  // Each list stands alone: one that fails, or that this user may not see, leaves the others in place.
  const paths = [
    '/api/table/events?rows=5',
    '/api/settings/nutify',
    '/api/ntfy/settings',
    '/api/telegram/settings',
    '/api/webhook/settings',
    '/api/settings/report/schedules',
  ]
  const results = await Promise.allSettled(paths.map((path) => fetchRawJson(path, targetId)))
  const payloads = results.map((result) => (result.status === 'fulfilled' ? result.value : {}))
  const failed = results.map((result) => result.status === 'rejected')

  return {
    ...parseMainPanelData({
      eventsPayload: payloads[0],
      emailPayload: payloads[1],
      ntfyPayload: payloads[2],
      telegramPayload: payloads[3],
      webhookPayload: payloads[4],
      schedulePayload: payloads[5],
    }),
    unavailable: {
      events: failed[0],
      alerts: failed.slice(1, 5).some(Boolean),
      schedules: failed[5],
    },
  }
}
