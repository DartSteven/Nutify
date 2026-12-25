/** Loads Chart.js with its streaming plugin once, only for the pages that draw live charts. */

import { applyTimezoneToCharts } from '../utils/displayTimezone'

export type ChartJsInstance = { destroy: () => void }

type ChartJsConstructor = new (context: CanvasRenderingContext2D, config: Record<string, unknown>) => ChartJsInstance

let loading: Promise<ChartJsConstructor> | null = null

async function loadAll(): Promise<ChartJsConstructor> {
  const [{ Chart, registerables }, { StreamingPlugin, RealTimeScale }, luxon] = await Promise.all([
    import('chart.js'),
    import('@aziham/chartjs-plugin-streaming'),
    import('luxon'),
    import('chartjs-adapter-luxon'),
  ])
  Chart.register(...registerables, StreamingPlugin, RealTimeScale)
  applyTimezoneToCharts(luxon.Settings)
  return Chart as unknown as ChartJsConstructor
}

export function loadChartJs(): Promise<ChartJsConstructor> {
  loading ??= loadAll().catch((error: unknown) => {
    loading = null
    throw error
  })
  return loading
}
