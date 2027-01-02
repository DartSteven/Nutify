/** Configuration, test, and event routing calls shared by every notification provider. */

import { requestSettingsJson, type JsonRecord } from './settingsShared'

export type ProviderChannel = 'ntfy' | 'telegram' | 'webhook'

function post(body: JsonRecord): RequestInit {
  return { method: 'POST', body: JSON.stringify(body) }
}

export function createProviderApi(channel: ProviderChannel) {
  const base = `/api/${channel}`
  return {
    listConfigs: () => requestSettingsJson(`${base}/configs`),
    getConfig: (configId: number) => requestSettingsJson(`${base}/config/${configId}`),
    saveConfig: (input: JsonRecord) => requestSettingsJson(`${base}/config`, post(input)),
    deleteConfig: (configId: number) => requestSettingsJson(`${base}/config/${configId}`, { method: 'DELETE' }),
    setDefault: (configId: number) => requestSettingsJson(`${base}/config/${configId}/default`, { method: 'POST' }),
    testForm: (input: JsonRecord, targetId: number | null) => requestSettingsJson(`${base}/test`, post(input), targetId),
    testConfig: (configId: number, targetId: number | null, eventType?: string) =>
      requestSettingsJson(
        `${base}/test/${configId}${eventType ? `?event_type=${encodeURIComponent(eventType)}` : ''}`,
        { method: 'POST' },
        targetId,
      ),
    getRoutes: (targetId: number | null) => requestSettingsJson(`${base}/settings`, {}, targetId),
    saveRoute: (input: { event_type: string; enabled: boolean; config_id: number | null }, targetId: number | null) =>
      requestSettingsJson(`${base}/setting`, post(input), targetId),
  }
}
