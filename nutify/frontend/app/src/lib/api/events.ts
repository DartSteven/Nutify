/**
 * UPS events.
 *
 * Filtered event pages and counters, both computed by the server on every
 * stored event.
 */

import { z } from 'zod'

import { requestJson, withTarget } from './client'

const eventSchema = z.object({
  id: z.number(),
  event_type: z.string(),
  acknowledged: z.boolean(),
  timestamp_utc_begin: z.string().nullable(),
  timestamp_utc_end: z.string().nullable(),
})

const searchSchema = z.object({
  total: z.number(),
  rows: z.array(eventSchema),
  stats: z.object({
    total: z.number(),
    today: z.number(),
    battery_seconds: z.number(),
    last_event_type: z.string().nullable(),
  }),
})

const resultSchema = z.object({ success: z.boolean(), message: z.string().optional() })

export type EventsApiRow = z.infer<typeof eventSchema>

export type EventFilters = {
  types: string[]
  hours: number | null
  offset: number
  limit: number
}

export function searchEvents(filters: EventFilters, targetId: number | null) {
  const query = new URLSearchParams({ offset: String(filters.offset), limit: String(filters.limit) })
  if (filters.types.length > 0) {
    query.set('types', filters.types.join(','))
  }
  if (filters.hours) {
    query.set('hours', String(filters.hours))
  }
  return requestJson(withTarget(`/api/events/search?${query}`, targetId), searchSchema)
}

export function acknowledgeEvents(eventIds: number[], targetId: number | null) {
  return requestJson(withTarget('/api/events/acknowledge/bulk', targetId), resultSchema, {
    method: 'POST',
    body: JSON.stringify({ event_ids: eventIds }),
  })
}

export function deleteEvents(eventIds: number[], targetId: number | null) {
  return requestJson(withTarget('/api/events/delete/bulk', targetId), resultSchema, {
    method: 'DELETE',
    body: JSON.stringify({ event_ids: eventIds }),
  })
}
