/**
 * Notification options and browser push devices.
 */

import { requestSettingsJson } from './settingsShared'

export type NotificationOptions = {
  target_id: number
  delay_seconds: number
  max_delay_seconds: number
  webpush_events: string[]
}

export type PushDevice = {
  id: number
  label: string
  username: string
  fingerprint: string
  created_at: string | null
  last_success_at: string | null
  last_error: string | null
}

export type PushStatus = {
  public_key: string
  devices: PushDevice[]
}

export async function getNotificationOptions(targetId: number | null): Promise<NotificationOptions> {
  const payload = await requestSettingsJson('/api/notifications/options', {}, targetId)
  return payload.data as NotificationOptions
}

export async function saveNotificationOptions(
  input: Partial<Pick<NotificationOptions, 'delay_seconds' | 'webpush_events'>>,
  targetId: number | null,
): Promise<NotificationOptions> {
  const payload = await requestSettingsJson(
    '/api/notifications/options',
    { method: 'POST', body: JSON.stringify(input) },
    targetId,
  )
  return payload.data as NotificationOptions
}

export async function getPushStatus(): Promise<PushStatus> {
  const payload = await requestSettingsJson('/api/webpush/status')
  return payload.data as PushStatus
}

export async function registerPushDevice(subscription: PushSubscriptionJSON, label: string) {
  return requestSettingsJson('/api/webpush/subscriptions', {
    method: 'POST',
    body: JSON.stringify({ subscription, label }),
  })
}

export async function deletePushDevice(deviceId: number) {
  return requestSettingsJson(`/api/webpush/subscriptions/${deviceId}`, { method: 'DELETE' })
}

export async function testPushDevice(deviceId: number) {
  return requestSettingsJson(`/api/webpush/subscriptions/${deviceId}/test`, { method: 'POST' })
}
