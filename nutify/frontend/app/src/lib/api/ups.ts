/**
 * Ups.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { z } from 'zod'

import { requestJson, withTarget } from './client'

const allDataSchema = z.object({
  success: z.boolean(),
  data: z.record(z.string(), z.unknown()),
})

export type TimeseriesPoint = {
  timestamp: number
  value: number
}

export async function getAllUpsData(targetId: number | null): Promise<Record<string, unknown>> {
  const url = withTarget('/api/data/all', targetId)
  const payload = await requestJson(url, allDataSchema)
  return payload.data
}
