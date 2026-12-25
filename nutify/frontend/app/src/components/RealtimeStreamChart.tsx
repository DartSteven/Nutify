/**
 * Live line chart of the last minute.
 *
 * It draws only readings that were received: nothing is invented to fill the chart when it opens,
 * values the UPS does not report get no line, and a lost connection leaves a gap.
 */

import { useEffect, useMemo, useRef } from 'react'

import { loadChartJs, type ChartJsInstance } from '../lib/charts/chartJsLoader'
import {
  REALTIME_FRAME_RATE,
  pauseRealtimeWhenHidden,
  resolveChartPixelRatio,
  resolveRealtimeDelayMs,
  resolveRealtimeRefreshMs,
} from '../lib/charts/realtimePerformance'
import { destroyChartSafely } from '../lib/charts/safeChartDestroy'
import { applyChartJsTheme, resolveChartTheme, watchChartTheme } from '../lib/charts/theme'
import { recentSamples } from '../lib/realtime/recentSamples'
import { useAppStore } from '../store/appStore'

type ChartPoint = { x: number; y: number | null }
type ChartContext = { data: { datasets: Array<{ data: ChartPoint[] }> } }

export type RealtimeAxisConfig = {
  id: string
  position: 'left' | 'right'
  title: string
  color?: string
  min?: number
  max?: number
  /** Upper end while the values stay below it. */
  suggestedMax?: number
  formatter?: (value: number) => string
}

export type RealtimeSeriesConfig = {
  key: string
  name: string
  color: string
  fillColor?: string
  yAxisId: string
  lineWidth?: number
  precision?: number
  unit?: string
  value: (payload: Record<string, unknown>) => number | null
  /** Text in the tooltip instead of the value with its unit. */
  describe?: (value: number) => string
}

type RealtimeStreamChartProps = {
  chartId: string
  latestData: Record<string, unknown>
  pollingIntervalMs: number
  series: RealtimeSeriesConfig[]
  axes: RealtimeAxisConfig[]
}

const DURATION_MS = 60_000
const MIN_STALE_MS = 15_000

function describeValue(config: RealtimeSeriesConfig, value: number): string {
  return config.describe?.(value) ?? `${value.toFixed(config.precision ?? 1)}${config.unit ? ` ${config.unit}` : ''}`
}

function buildScales(axes: RealtimeAxisConfig[]) {
  const theme = resolveChartTheme()
  return Object.fromEntries(axes.map((axis) => [axis.id, {
    type: 'linear',
    position: axis.position,
    min: axis.min,
    max: axis.max,
    suggestedMax: axis.suggestedMax,
    title: { display: true, text: axis.title, color: axis.color ?? theme.textColor },
    grid: { drawOnChartArea: axis.position === 'left', color: theme.gridColor },
    ticks: {
      color: axis.color ?? theme.mutedTextColor,
      callback: (value: number | string) => axis.formatter?.(Number(value)) ?? Number(value).toFixed(0),
    },
  }]))
}

export function RealtimeStreamChart({ chartId, latestData, pollingIntervalMs, series, axes }: RealtimeStreamChartProps) {
  const targetId = useAppStore((state) => state.activeTargetId)
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const latestRef = useRef({ data: latestData, at: 0 })
  const refreshMs = resolveRealtimeRefreshMs(pollingIntervalMs)
  const staleMs = Math.max(MIN_STALE_MS, pollingIntervalMs * 3)

  useEffect(() => {
    latestRef.current = { data: latestData, at: Date.now() }
  }, [latestData])

  const samples = recentSamples(targetId, DURATION_MS)
  const reportedKeys = series
    .filter((config) => config.value(latestData) !== null || samples.some((sample) => config.value(sample.data) !== null))
    .map((config) => config.key)
    .join('|')
  const reported = useMemo(() => {
    const keys = reportedKeys.split('|')
    return series.filter((config) => keys.includes(config.key))
  }, [reportedKeys, series])

  useEffect(() => {
    if (!reported.length) {
      return
    }
    let disposed = false
    let chart: ChartJsInstance | null = null
    let unwatchTheme = () => {}

    const onRefresh = (context: ChartContext) => {
      const { data, at } = latestRef.current
      if (!Object.keys(data).length) {
        // The page has just opened: the line goes on when the next reading arrives.
        return
      }
      const now = Date.now()
      const fresh = now - at < staleMs
      reported.forEach((config, index) => {
        context.data.datasets[index]?.data.push({ x: now, y: fresh ? config.value(data) : null })
      })
    }

    const mount = async () => {
      const Chart = await loadChartJs()
      const context = canvasRef.current?.getContext('2d')
      if (disposed || !context) {
        return
      }
      const received = recentSamples(targetId, DURATION_MS)
      const usedAxes = axes.filter((axis) => reported.some((config) => config.yAxisId === axis.id))
      const coloredAxes = usedAxes.filter((axis) => axis.color).map((axis) => axis.id)
      const theme = resolveChartTheme()
      const created = new Chart(context, {
        type: 'line',
        data: {
          datasets: reported.map((config) => ({
            label: config.name,
            data: received.map((sample): ChartPoint => ({ x: sample.at, y: config.value(sample.data) })),
            borderColor: config.color,
            backgroundColor: config.fillColor ?? `${config.color}22`,
            borderWidth: config.lineWidth ?? 2,
            pointRadius: 0,
            yAxisID: config.yAxisId,
            fill: Boolean(config.fillColor),
          })),
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          devicePixelRatio: resolveChartPixelRatio(),
          normalized: true,
          animation: false,
          interaction: { intersect: false, mode: 'nearest', axis: 'x' },
          plugins: {
            legend: { display: true, labels: { color: theme.textColor, padding: 15 } },
            tooltip: {
              backgroundColor: theme.tooltipBackground,
              titleColor: theme.tooltipTextColor,
              bodyColor: theme.tooltipTextColor,
              callbacks: {
                label: (item: { datasetIndex: number; parsed: { y: number } }) => {
                  const config = reported[item.datasetIndex]
                  return `${config.name}: ${describeValue(config, item.parsed.y)}`
                },
              },
            },
          },
          scales: {
            x: {
              type: 'realtime',
              realtime: {
                duration: DURATION_MS,
                refresh: refreshMs,
                delay: resolveRealtimeDelayMs(refreshMs),
                frameRate: REALTIME_FRAME_RATE,
                pause: pauseRealtimeWhenHidden,
                ttl: DURATION_MS,
                onRefresh,
              },
              time: {
                unit: 'second',
                displayFormats: { second: 'HH:mm:ss' },
                tooltipFormat: 'HH:mm:ss',
              },
              ticks: { color: theme.mutedTextColor, autoSkip: true, autoSkipPadding: 20, maxRotation: 0 },
              grid: { color: theme.gridColor },
            },
            ...buildScales(usedAxes),
          },
        },
      })
      const applyTheme = () => applyChartJsTheme(created, {
        preserveTickColors: coloredAxes,
        preserveTitleColors: coloredAxes,
      })
      chart = created
      applyTheme()
      unwatchTheme = watchChartTheme(applyTheme)
    }

    mount().catch((error: unknown) => console.error('Live chart could not be started', error))

    return () => {
      disposed = true
      unwatchTheme()
      destroyChartSafely(chart, 'RealtimeStreamChart')
    }
  }, [axes, refreshMs, reported, staleMs, targetId])

  if (!reported.length) {
    return <p className="chart_empty">The UPS does not report these values</p>
  }
  return <canvas ref={canvasRef} id={chartId} />
}
