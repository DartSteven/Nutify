/** Webhook settings on top of the shared provider section. */

import { useProviderSection, type ProviderConfig } from '../shared/useProviderSection'

type WebhookConfig = ProviderConfig & {
  name: string
  url: string
  server_type: string
  content_type: string
  auth_type: string
  auth_username: string
  render_mode: string
  include_ups_data: boolean
  verify_ssl: boolean
  custom_headers: string
}

type WebhookForm = {
  id: number | null
  serverType: string
  name: string
  url: string
  contentType: string
  includeUpsData: boolean
  verifySsl: boolean
  authType: string
  authUsername: string
  authPassword: string
  authToken: string
  renderMode: string
  customHeaders: string
}

const DISCORD_HEADERS =
  '{"X-Title":"UPS Alert","X-Content":"UPS notification from Nutify","X-Username":"Nutify UPS Monitor"}'

const DEFAULT_FORM: WebhookForm = {
  id: null,
  serverType: 'custom',
  name: 'My Webhook',
  url: '',
  contentType: 'application/json',
  includeUpsData: true,
  verifySsl: true,
  authType: 'none',
  authUsername: '',
  authPassword: '',
  authToken: '',
  renderMode: 'graphic',
  customHeaders: '',
}

export function useWebhookSectionController() {
  const section = useProviderSection<WebhookConfig, WebhookForm>({
    channel: 'webhook',
    label: 'Webhook',
    defaultForm: DEFAULT_FORM,
    parseConfig: (row) => ({
      name: String(row.name ?? 'Webhook'),
      url: String(row.url ?? ''),
      server_type: String(row.server_type ?? 'custom'),
      content_type: String(row.content_type ?? 'application/json'),
      auth_type: String(row.auth_type ?? 'none'),
      auth_username: String(row.auth_username ?? ''),
      render_mode: String(row.render_mode ?? 'graphic'),
      include_ups_data: Boolean(row.include_ups_data),
      verify_ssl: Boolean(row.verify_ssl),
      custom_headers: String(row.custom_headers ?? ''),
    }),
    toForm: (config) => ({
      id: config.id,
      serverType: config.server_type,
      name: config.name,
      url: config.url,
      contentType: config.content_type,
      includeUpsData: config.include_ups_data,
      verifySsl: config.verify_ssl,
      authType: config.auth_type,
      authUsername: config.auth_username,
      authPassword: '',
      authToken: '',
      renderMode: config.render_mode,
      customHeaders: config.custom_headers,
    }),
    toPayload: (form) => ({
      server_type: form.serverType,
      name: form.name,
      url: form.url,
      content_type: form.contentType,
      auth_type: form.authType,
      auth_username: form.authUsername,
      auth_password: form.authPassword,
      auth_token: form.authToken,
      render_mode: form.renderMode,
      include_ups_data: form.includeUpsData,
      verify_ssl: form.verifySsl,
      custom_headers: form.customHeaders,
    }),
    validate: (form) => (form.url.trim() ? null : 'Please enter a webhook URL'),
    optionLabel: (config) => config.name,
  })

  const handleServerTypeChange = (serverType: string) => {
    section.setForm((form) =>
      serverType === 'discord'
        ? { ...form, serverType, contentType: 'application/json', authType: 'none', customHeaders: DISCORD_HEADERS }
        : { ...form, serverType },
    )
  }

  return { ...section, handleServerTypeChange }
}
