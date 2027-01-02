/** ntfy settings on top of the shared provider section. */

import { useProviderSection, type ProviderConfig } from '../shared/useProviderSection'

type NtfyConfig = ProviderConfig & {
  server_type: string
  server: string
  topic: string
  use_auth: boolean
  username: string
  priority: number
  use_tags: boolean
  render_mode: string
}

type NtfyForm = {
  id: number | null
  serverType: string
  customServer: string
  topic: string
  useAuth: boolean
  username: string
  password: string
  priority: string
  useTags: boolean
  renderMode: string
}

const DEFAULT_FORM: NtfyForm = {
  id: null,
  serverType: 'ntfy.sh',
  customServer: '',
  topic: '',
  useAuth: false,
  username: '',
  password: '',
  priority: '3',
  useTags: true,
  renderMode: 'graphic',
}

export function useNtfySectionController() {
  return useProviderSection<NtfyConfig, NtfyForm>({
    channel: 'ntfy',
    label: 'Ntfy',
    defaultForm: DEFAULT_FORM,
    parseConfig: (row) => ({
      server_type: String(row.server_type ?? 'ntfy.sh'),
      server: String(row.server ?? 'https://ntfy.sh'),
      topic: String(row.topic ?? ''),
      use_auth: Boolean(row.use_auth),
      username: String(row.username ?? ''),
      priority: Number(row.priority ?? 3),
      use_tags: Boolean(row.use_tags),
      render_mode: String(row.render_mode ?? 'graphic'),
    }),
    toForm: (config) => ({
      id: config.id,
      serverType: config.server_type,
      customServer: config.server_type === 'custom' ? config.server : '',
      topic: config.topic,
      useAuth: config.use_auth,
      username: config.username,
      password: '',
      priority: String(config.priority),
      useTags: config.use_tags,
      renderMode: config.render_mode,
    }),
    toPayload: (form) => ({
      server_type: form.serverType,
      server: form.serverType === 'ntfy.sh' ? 'https://ntfy.sh' : form.customServer,
      topic: form.topic,
      use_auth: form.useAuth,
      username: form.username,
      password: form.password,
      priority: Number(form.priority || '3'),
      use_tags: form.useTags,
      render_mode: form.renderMode,
    }),
    validate: (form) => {
      if (!form.topic.trim()) {
        return 'Please enter a topic name'
      }
      return form.serverType === 'custom' && !form.customServer.trim() ? 'Please enter a server URL' : null
    },
    optionLabel: (config) => `${config.server_type === 'ntfy.sh' ? 'ntfy.sh' : config.server} - ${config.topic}`,
  })
}
