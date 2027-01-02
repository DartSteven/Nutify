/**
 * Eventspage.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { useMemo, useState } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { confirmAction, showAlert, t } from '../../i18n/translate'
import { acknowledgeEvents, deleteEvents, searchEvents } from '../../lib/api/events'
import { getVariableConfig } from '../../lib/api/settings'
import { useAppStore } from '../../store/appStore'
import {
  EVENT_TYPE_LABELS,
  formatDateTime,
  formatDuration,
  formatEventType,
  getEventDurationLabel,
  matchingEventTypes,
  type NotificationPermission,
} from './helpers'

const PAGE_SIZE = 50
const TIME_RANGE_HOURS: Record<string, number | null> = { '24h': 24, '7d': 168, '30d': 720, all: null }

function notify(message: string, type: 'success' | 'error' | 'warning' | 'info') {
  const notifyFn = (window as Window & { notify?: (text: string, level: string, timeout?: number) => void }).notify
  if (typeof notifyFn === 'function') {
    notifyFn(message, type, 5000)
    return
  }
  if (type === 'error') {
    showAlert(message)
  }
}

export function EventsPage() {
  const bootstrapTimezone = useAppStore((state) => state.bootstrap?.timezone ?? 'UTC')
  const activeTargetId = useAppStore((state) => state.activeTargetId)
  const isAdmin = useAppStore((state) => Boolean(state.bootstrap?.settings?.is_admin))

  const { data: variableConfig } = useQuery({
    queryKey: ['events', 'variable-config', activeTargetId],
    queryFn: () => getVariableConfig(activeTargetId),
    staleTime: 10_000,
    refetchInterval: 30_000,
  })

  const timezone = useMemo(() => {
    const scopedTimezone = String(variableConfig?.timezone ?? '').trim()
    return scopedTimezone || bootstrapTimezone
  }, [bootstrapTimezone, variableConfig?.timezone])

  const queryClient = useQueryClient()
  const [eventTypeFilter, setEventTypeFilter] = useState('all')
  const [timeFilter, setTimeFilter] = useState('24h')
  const [searchValue, setSearchValue] = useState('')
  const [page, setPage] = useState(0)
  const [selectedEventIds, setSelectedEventIds] = useState<number[]>([])
  const [notificationPermission, setNotificationPermission] = useState<NotificationPermission>(
    typeof Notification !== 'undefined' ? Notification.permission : 'default',
  )
  const notificationsEnabled = notificationPermission === 'granted'

  const types = useMemo(() => {
    const byType = eventTypeFilter === 'all' ? null : [eventTypeFilter]
    if (!searchValue.trim()) {
      return byType ?? []
    }
    const found = matchingEventTypes(searchValue).filter((code) => !byType || byType.includes(code))
    // An empty list means "every type", so a search without results asks for a code that does not exist.
    return found.length > 0 ? found : ['NONE']
  }, [eventTypeFilter, searchValue])
  const filters = { types, hours: TIME_RANGE_HOURS[timeFilter], offset: page * PAGE_SIZE, limit: PAGE_SIZE }

  const eventsQuery = useQuery({
    queryKey: ['events', 'search', activeTargetId, filters],
    queryFn: () => searchEvents(filters, activeTargetId),
    refetchInterval: 30_000,
    placeholderData: keepPreviousData,
  })
  const rows = eventsQuery.data?.rows ?? []
  const stats = eventsQuery.data?.stats
  const total = eventsQuery.data?.total ?? 0
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE))

  const changeMutation = useMutation({
    mutationFn: ({ action, ids }: { action: 'acknowledge' | 'delete'; ids: number[] }) =>
      action === 'delete' ? deleteEvents(ids, activeTargetId) : acknowledgeEvents(ids, activeTargetId),
    onSuccess: async (_result, { action, ids }) => {
      setSelectedEventIds((previous) => previous.filter((id) => !ids.includes(id)))
      if (action === 'delete' && ids.length >= rows.length) {
        setPage((current) => Math.max(0, current - 1))
      }
      await queryClient.invalidateQueries({ queryKey: ['events', 'search'] })
      notify(t(action === 'delete' ? 'Events deleted successfully' : 'Events updated successfully'), 'success')
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : t('Error updating events'), 'error')
    },
  })

  const updateFilter = (apply: () => void) => {
    apply()
    setPage(0)
    setSelectedEventIds([])
  }

  const allRowsSelected = rows.length > 0 && rows.every((row) => selectedEventIds.includes(row.id))

  const toggleSelectAll = (checked: boolean) => {
    const pageIds = rows.map((row) => row.id)
    setSelectedEventIds((previous) => {
      const others = previous.filter((id) => !pageIds.includes(id))
      return checked ? [...others, ...pageIds] : others
    })
  }

  const toggleRowSelection = (rowId: number, checked: boolean) => {
    setSelectedEventIds((previous) => {
      const others = previous.filter((id) => id !== rowId)
      return checked ? [...others, rowId] : others
    })
  }

  const acknowledge = (ids: number[]) => {
    if (ids.length === 0) {
      notify(t('Select at least one event'), 'warning')
      return
    }
    changeMutation.mutate({ action: 'acknowledge', ids })
  }

  const remove = (ids: number[], question: string) => {
    if (ids.length === 0) {
      notify(t('Select at least one event'), 'warning')
      return
    }
    if (confirmAction(question)) {
      changeMutation.mutate({ action: 'delete', ids })
    }
  }

  const requestNotificationPermission = async () => {
    if (!('Notification' in window)) {
      notify('Desktop notifications are not supported in this browser', 'warning')
      return
    }
    if (!window.isSecureContext) {
      notify('Notifications require a secure connection (HTTPS)', 'warning')
      return
    }

    try {
      const permission = (await Notification.requestPermission()) as NotificationPermission
      setNotificationPermission(permission)

      if (permission === 'granted') {
        notify('Notifications enabled successfully', 'success')
      } else if (permission === 'denied') {
        notify('Notifications blocked', 'error')
      }
    } catch {
      notify('Error requesting notification permission', 'error')
    }
  }

  return (
    <div className="events_container">
      <div className="events_header">
        <h2 className="events_title">UPS Events</h2>
        <div className="events_actions">
          <button
            id="toggleNotifications"
            className={[
              'options_btn',
              notificationPermission === 'default' || notificationsEnabled
                ? 'options_btn_primary'
                : 'options_btn_secondary',
            ].join(' ')}
            type="button"
            onClick={() => void requestNotificationPermission()}
          >
            <i className="fas fa-bell" />
            {notificationPermission === 'default'
              ? ' Notifications'
              : ` Notifications ${notificationsEnabled ? 'On' : 'Off'}`}
          </button>
        </div>
      </div>

      <div className="stats_grid">
        <div className="stat_card">
          <div className="stat-icon">
            <i className="fas fa-list" />
          </div>
          <div className="stat-content">
            <div className="stat-header">
              <span className="stat-label">Total Events</span>
            </div>
            <span id="totalEvents" className="stat-value">
              {stats?.total ?? '–'}
            </span>
          </div>
        </div>
        <div className="stat_card">
          <div className="stat-icon">
            <i className="fas fa-calendar-day" />
          </div>
          <div className="stat-content">
            <div className="stat-header">
              <span className="stat-label">Today's Events</span>
            </div>
            <span id="todayEvents" className="stat-value">
              {stats?.today ?? '–'}
            </span>
          </div>
        </div>
        <div className="stat_card">
          <div className="stat-icon">
            <i className="fas fa-clock" />
          </div>
          <div className="stat-content">
            <div className="stat-header">
              <span className="stat-label">Battery Time</span>
            </div>
            <span id="batteryTime" className="stat-value">
              {stats ? formatDuration(stats.battery_seconds) : '–'}
            </span>
          </div>
        </div>
        <div className="stat_card">
          <div className="stat-icon">
            <i className="fas fa-history" />
          </div>
          <div className="stat-content">
            <div className="stat-header">
              <span className="stat-label">Last Event</span>
            </div>
            <span id="lastEvent" className="stat-value">
              {stats?.last_event_type ? formatEventType(stats.last_event_type) : '–'}
            </span>
          </div>
        </div>
      </div>

      <div className="events_filters">
        <div className="events_filter_group">
          <label htmlFor="eventTypeFilter">Event Type</label>
          <select id="eventTypeFilter" value={eventTypeFilter} onChange={(event) => updateFilter(() => setEventTypeFilter(event.target.value))}>
            <option value="all">All Types</option>
            {Object.entries(EVENT_TYPE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </div>
        <div className="events_filter_group">
          <label htmlFor="timeFilter">Time Range</label>
          <select id="timeFilter" value={timeFilter} onChange={(event) => updateFilter(() => setTimeFilter(event.target.value))}>
            <option value="24h">Last 24 Hours</option>
            <option value="7d">Last 7 Days</option>
            <option value="30d">Last 30 Days</option>
            <option value="all">All Time</option>
          </select>
        </div>
        <div className="events_filter_group">
          <label htmlFor="searchInput">Search</label>
          <input
            id="searchInput"
            type="text"
            placeholder="Search events..."
            value={searchValue}
            onChange={(event) => updateFilter(() => setSearchValue(event.target.value))}
          />
        </div>
      </div>

      <div className="events_actions" style={{ marginTop: '1rem' }}>
        <button id="acknowledgeSelectedBtn" className="options_btn options_btn_primary" type="button" disabled={changeMutation.isPending} onClick={() => acknowledge(selectedEventIds)}>
          <i className="fas fa-check" />
          Mark Selected as Seen
        </button>
        {isAdmin ? (
          <button id="deleteSelectedBtn" className="options_btn options_btn_secondary" type="button" disabled={changeMutation.isPending} onClick={() => remove(selectedEventIds, 'Are you sure you want to delete the selected events?')}>
            <i className="fas fa-trash" />
            Delete Selected
          </button>
        ) : null}
      </div>

      <div className="events_table_container">
        <table className="events_table">
          <thead>
            <tr>
              <th>
                <input id="selectAll" type="checkbox" checked={allRowsSelected} onChange={(event) => toggleSelectAll(event.target.checked)} />
              </th>
              <th>Time</th>
              <th>Event</th>
              <th>Status</th>
              <th>Duration</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody id="eventsTableBody">
            {rows.length === 0 ? (
              <tr>
                <td className="events_empty" colSpan={6}>{eventsQuery.isError ? 'Error loading events' : eventsQuery.isPending ? 'Loading events...' : 'No events in this period'}</td>
              </tr>
            ) : null}
            {rows.map((row) => (
              <tr key={row.id}>
                <td>
                  <input
                    className="event-checkbox"
                    type="checkbox"
                    value={row.id}
                    checked={selectedEventIds.includes(row.id)}
                    onChange={(event) => toggleRowSelection(row.id, event.target.checked)}
                  />
                </td>
                <td>{formatDateTime(row.timestamp_utc_begin, timezone)}</td>
                <td>
                  <span className={`event_badge ${row.event_type.toLowerCase()}`}>{formatEventType(row.event_type)}</span>
                </td>
                <td>
                  <span className={`status-badge ${row.acknowledged ? 'seen' : 'new'}`}>{row.acknowledged ? 'Seen' : 'New'}</span>
                </td>
                <td>{getEventDurationLabel(row)}</td>
                <td>
                  <div className="event_actions">
                    {!row.acknowledged ? (
                      <button className="event_action_btn" type="button" onClick={() => acknowledge([row.id])}>
                        <i className="fas fa-check" />
                      </button>
                    ) : null}
                    {isAdmin ? (
                      <button className="event_action_btn" type="button" onClick={() => remove([row.id], 'Are you sure you want to delete this event?')}>
                        <i className="fas fa-trash" />
                      </button>
                    ) : null}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {total > PAGE_SIZE ? (
        <div className="events_actions" style={{ marginTop: '1rem' }}>
          <button className="options_btn options_btn_secondary" type="button" disabled={page === 0} onClick={() => setPage(page - 1)}>
            <i className="fas fa-chevron-left" /> Newer
          </button>
          <span>{page + 1} / {pageCount}</span>
          <button className="options_btn options_btn_secondary" type="button" disabled={page + 1 >= pageCount} onClick={() => setPage(page + 1)}>
            Older <i className="fas fa-chevron-right" />
          </button>
        </div>
      ) : null}
    </div>
  )
}
