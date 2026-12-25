/** Live values and history for the console home. */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import { deviceDetailsKey, getDeviceDetails, type DeviceDetails } from '../../../lib/api/device'
import { getOverview, type Overview } from '../../../lib/api/overview'
import { getVariableConfig } from '../../../lib/api/settings'
import { getAllUpsData } from '../../../lib/api/ups'
import { useCacheWebSocketManager } from '../../../lib/realtime/cacheWebSocketManager'
import { useAppStore } from '../../../store/appStore'
import { loadMainPanelData } from '../mainPanelData'
import type { MainPanelData } from '../mainPageSupport'
import { readSnapshot, type ConsoleReading } from './consoleReading'

export type ConsoleData = {
  reading: ConsoleReading
  overview: Overview | undefined
  overviewFailed: boolean
  details: DeviceDetails | undefined
  panel: MainPanelData | undefined
}

export function useConsoleData(): ConsoleData {
  const monitoringProfile = useAppStore((state) => state.bootstrap?.monitoring.monitoring_profile ?? 'single')
  const targetId = useAppStore((state) => state.activeTargetId)
  const [live, setLive] = useState<Record<string, unknown> | null>(null)
  const targetRef = useRef(targetId)

  const { data: initial } = useQuery({
    queryKey: ['main', 'snapshot', targetId],
    queryFn: () => getAllUpsData(targetId),
  })
  const { data: config } = useQuery({
    queryKey: ['main', 'variable-config', targetId],
    queryFn: () => getVariableConfig(targetId),
    staleTime: 10_000,
  })
  const { data: overview, isError } = useQuery({
    queryKey: ['main', 'overview', targetId],
    queryFn: () => getOverview(targetId),
    refetchInterval: 60_000,
  })
  const { data: details } = useQuery({
    queryKey: deviceDetailsKey(targetId),
    queryFn: () => getDeviceDetails(targetId),
    refetchInterval: 60_000,
  })
  const { data: panel } = useQuery({
    queryKey: ['main', 'panel', targetId],
    queryFn: () => loadMainPanelData(targetId),
    refetchInterval: 30_000,
  })

  useEffect(() => {
    if (targetRef.current !== targetId) {
      targetRef.current = targetId
      setLive(null)
    }
  }, [targetId])

  const onUpdate = useCallback((payload: Record<string, unknown>) => setLive(payload), [])
  useCacheWebSocketManager({ onUpdate, monitoringProfile, activeTargetId: targetId })

  const reading = useMemo(
    () => readSnapshot(live ?? initial ?? {}, config?.ups_realpower_nominal ?? null),
    [config?.ups_realpower_nominal, initial, live],
  )
  return { reading, overview, overviewFailed: isError, details, panel }
}
