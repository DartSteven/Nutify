/** State and actions shared by the ntfy, Telegram, and webhook settings. */

import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { createProviderApi, type ProviderChannel } from '../../../../lib/api/notificationProviders'
import type { JsonRecord } from '../../../../lib/api/settingsShared'
import { useAppStore } from '../../../../store/appStore'
import type { LegacyNotificationSelection } from './LegacyNotificationGrid'
import { LEGACY_NOTIFICATION_EVENTS } from './notificationEvents'

type StatusAlert = { tone: 'success' | 'error'; message: string } | null
type Selections = Record<string, LegacyNotificationSelection>

export type ProviderConfig = { id: number; is_default: boolean }
export type ProviderForm = { id: number | null }

type ProviderDefinition<Config extends ProviderConfig, Form extends ProviderForm> = {
  channel: ProviderChannel
  label: string
  defaultForm: Form
  parseConfig: (row: JsonRecord) => Omit<Config, 'id' | 'is_default'>
  toForm: (config: Config) => Form
  toPayload: (form: Form) => JsonRecord
  /** Return why the form cannot be tested yet, or null. */
  validate: (form: Form) => string | null
  optionLabel: (config: Config) => string
}

const NOT_ROUTED: LegacyNotificationSelection = { enabled: false, configId: '' }

function record(value: unknown): JsonRecord {
  return value && typeof value === 'object' ? (value as JsonRecord) : {}
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback
}

function parseSelections(payload: unknown): Selections {
  const settings = record(record(payload).settings)
  return Object.fromEntries(
    LEGACY_NOTIFICATION_EVENTS.map(({ eventType }) => {
      const row = record(settings[eventType])
      return [eventType, { enabled: Boolean(row.enabled), configId: String(row.config_id ?? '') }]
    }),
  )
}

export function useProviderSection<Config extends ProviderConfig, Form extends ProviderForm>(
  definition: ProviderDefinition<Config, Form>,
) {
  const { channel, label, defaultForm, parseConfig, toForm, toPayload, validate, optionLabel } = definition
  const api = useMemo(() => createProviderApi(channel), [channel])
  const queryClient = useQueryClient()
  const activeTargetId = useAppStore((state) => state.activeTargetId)
  const configsKey = ['settings', channel, 'configs']
  const routesKey = ['settings', channel, 'routes', activeTargetId]

  const [status, setStatus] = useState<StatusAlert>(null)
  const [optionsStatus, setOptionsStatus] = useState<StatusAlert>(null)
  const [isFormVisible, setIsFormVisible] = useState(false)
  const [saveVisible, setSaveVisible] = useState(false)
  const [form, setForm] = useState<Form>(defaultForm)
  const [formTestBusy, setFormTestBusy] = useState(false)
  const [configTestBusy, setConfigTestBusy] = useState<number | null>(null)
  const [eventTestBusy, setEventTestBusy] = useState<string | null>(null)
  const [selections, setSelections] = useState<Selections>(() => parseSelections(null))

  const configsQuery = useQuery({ queryKey: configsKey, queryFn: api.listConfigs })
  const routesQuery = useQuery({ queryKey: routesKey, queryFn: () => api.getRoutes(activeTargetId) })

  const readConfig = (row: JsonRecord): Config =>
    ({ ...parseConfig(row), id: Number(row.id), is_default: Boolean(row.is_default) }) as Config
  const rows = configsQuery.data?.configs
  const configs = Array.isArray(rows) ? rows.map(record).map(readConfig) : []
  const configOptions = configs.map((config) => ({
    value: String(config.id),
    label: `${optionLabel(config)}${config.is_default ? ' (Default)' : ''}`,
  }))

  useEffect(() => {
    setSelections(parseSelections(routesQuery.data))
  }, [routesQuery.data])

  const refresh = () => queryClient.invalidateQueries({ queryKey: ['settings', channel] })

  const closeForm = () => {
    setIsFormVisible(false)
    setSaveVisible(false)
    setForm(defaultForm)
  }

  const saveMutation = useMutation({
    mutationFn: () => api.saveConfig({ ...toPayload(form), id: form.id ?? undefined }),
    onSuccess: async () => {
      setStatus({ tone: 'success', message: `${label} configuration saved successfully` })
      closeForm()
      await refresh()
    },
    onError: (error) =>
      setStatus({ tone: 'error', message: errorMessage(error, `Failed to save ${label} configuration`) }),
  })

  const deleteMutation = useMutation({
    mutationFn: api.deleteConfig,
    onSuccess: async () => {
      setStatus({ tone: 'success', message: `${label} configuration deleted successfully` })
      await refresh()
    },
    onError: (error) =>
      setStatus({ tone: 'error', message: errorMessage(error, `Failed to delete ${label} configuration`) }),
  })

  const setDefaultMutation = useMutation({
    mutationFn: api.setDefault,
    onSuccess: async () => {
      setStatus({ tone: 'success', message: `Default ${label} configuration updated` })
      await refresh()
    },
    onError: (error) =>
      setStatus({ tone: 'error', message: errorMessage(error, `Failed to update default ${label} configuration`) }),
  })

  const routeMutation = useMutation({
    mutationFn: ({ eventType, selection }: { eventType: string; selection: LegacyNotificationSelection }) =>
      api.saveRoute(
        {
          event_type: eventType,
          enabled: selection.enabled,
          config_id: selection.enabled ? Number(selection.configId) : null,
        },
        activeTargetId,
      ),
    onSuccess: (_, { eventType, selection }) =>
      setOptionsStatus(
        selection.enabled
          ? { tone: 'success', message: `${label} notifications for ${eventType} events enabled` }
          : null,
      ),
    onError: (error) =>
      setOptionsStatus({ tone: 'error', message: errorMessage(error, `Failed to update ${label} notification setting`) }),
    onSettled: async (_data, error) => {
      if (error) {
        // Show what the server really holds instead of the refused choice.
        setSelections(parseSelections(routesQuery.data))
      }
      await queryClient.invalidateQueries({ queryKey: routesKey })
    },
  })

  const route = (eventType: string, selection: LegacyNotificationSelection) => {
    setSelections((current) => ({ ...current, [eventType]: selection }))
    routeMutation.mutate({ eventType, selection })
  }

  const handleConfigChange = (eventType: string, configId: string) =>
    route(eventType, Number(configId) > 0 ? { enabled: true, configId } : NOT_ROUTED)

  const selectedConfigId = (eventType: string): string | null => {
    const configId = selections[eventType]?.configId ?? ''
    if (Number(configId) > 0) {
      return configId
    }
    setOptionsStatus({ tone: 'error', message: `Please select a ${label} configuration first` })
    return null
  }

  const handleEnabledChange = (eventType: string, enabled: boolean) => {
    if (!enabled) {
      route(eventType, NOT_ROUTED)
      return
    }
    const configId = selectedConfigId(eventType)
    if (configId) {
      route(eventType, { enabled: true, configId })
    }
  }

  const handleEventTest = async (eventType: string) => {
    const configId = selectedConfigId(eventType)
    if (!configId) {
      return
    }
    setEventTestBusy(eventType)
    try {
      await api.testConfig(Number(configId), activeTargetId, eventType)
      setOptionsStatus({ tone: 'success', message: `Test notification for ${eventType} sent successfully` })
    } catch (error) {
      setOptionsStatus({ tone: 'error', message: errorMessage(error, 'Failed to send test notification') })
    } finally {
      setEventTestBusy(null)
    }
  }

  const handleTestConfig = async (configId: number) => {
    setConfigTestBusy(configId)
    try {
      await api.testConfig(configId, activeTargetId)
      setStatus({ tone: 'success', message: 'Test notification sent successfully' })
    } catch (error) {
      setStatus({ tone: 'error', message: errorMessage(error, 'Failed to send test notification') })
    } finally {
      setConfigTestBusy(null)
    }
  }

  const handleAddConfig = () => {
    setForm(defaultForm)
    setSaveVisible(false)
    setStatus(null)
    setIsFormVisible(true)
  }

  const handleEditConfig = async (configId: number) => {
    try {
      const payload = await api.getConfig(configId)
      setForm(toForm(readConfig(record(payload.config))))
      setStatus(null)
      setSaveVisible(true)
      setIsFormVisible(true)
    } catch (error) {
      setStatus({ tone: 'error', message: errorMessage(error, 'Failed to load configuration') })
    }
  }

  const handleTestForm = async () => {
    const problem = validate(form)
    if (problem) {
      setStatus({ tone: 'error', message: problem })
      return
    }
    setFormTestBusy(true)
    try {
      await api.testForm({ ...toPayload(form), id: form.id ?? undefined }, activeTargetId)
      setStatus({ tone: 'success', message: 'Test notification sent successfully' })
      setSaveVisible(true)
    } catch (error) {
      setStatus({ tone: 'error', message: errorMessage(error, 'Failed to send test notification') })
      // A new configuration is saved only after a test that works.
      setSaveVisible(form.id !== null)
    } finally {
      setFormTestBusy(false)
    }
  }

  return {
    status,
    optionsStatus,
    isFormVisible,
    saveVisible,
    form,
    setForm,
    formTestBusy,
    configTestBusy,
    eventTestBusy,
    selections,
    configs,
    configOptions,
    saveMutation,
    deleteMutation,
    setDefaultMutation,
    closeForm,
    handleAddConfig,
    handleEditConfig,
    handleTestForm,
    handleTestConfig,
    handleConfigChange,
    handleEnabledChange,
    handleEventTest,
  }
}
