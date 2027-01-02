/**
 * Batterycharts.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import {
  formatChartAxisTimestamp,
  formatCsvTimestamp,
  spansMultipleLocalDates,
} from '../../lib/utils/chartDateTime'
import { parseHistorySeries, type Point } from '../../lib/utils/measures'
import { asRecord } from '../../lib/utils/records'

export type BatteryHistoryPayload = {
  charge: Point[]
  runtime: Point[]
  voltage: Point[]
  temperature: Point[]
}

export function parseHistoryPayload(payload: unknown): BatteryHistoryPayload {
  const source = asRecord(asRecord(payload).data)
  return {
    charge: parseHistorySeries(source.battery_charge),
    runtime: parseHistorySeries(source.battery_runtime),
    voltage: parseHistorySeries(source.battery_voltage),
    temperature: parseHistorySeries(source.battery_temperature),
  }
}

export function buildBatteryCombinedSeries(history: BatteryHistoryPayload) {
  return [
    {
      name: 'Battery Level',
      data: history.charge.map((point) => ({ x: point.timestamp, y: point.value })),
      color: '#2E93fA',
      type: 'line',
    },
    {
      name: 'Runtime',
      data: history.runtime.map((point) => ({ x: point.timestamp, y: point.value / 60 })),
      color: '#66DA26',
      type: 'line',
    },
    {
      name: 'Voltage',
      data: history.voltage.map((point) => ({ x: point.timestamp, y: point.value })),
      color: '#FF9800',
      type: 'line',
    },
  ].filter((series) => series.data.length > 0)
}

/** Every line has its own axis, so the axes follow the series that are shown. */
export function buildBatteryCombinedOptions(
  timezone: string,
  series: ReturnType<typeof buildBatteryCombinedSeries>,
  forceDate = false,
) {
  const timestamps = series.flatMap((item) => item.data.map((point) => point.x))
  const isShown = (name: string) => series.some((item) => item.name === name)
  const includeDate = forceDate || spansMultipleLocalDates(timestamps, timezone)
  return {
    chart: {
      type: 'line',
      height: 450,
      animations: {
        enabled: true,
        easing: 'linear',
        dynamicAnimation: {
          speed: 1000,
        },
      },
      toolbar: {
        show: true,
        export: { csv: { categoryFormatter: (value: number) => formatCsvTimestamp(value, timezone) } },
      },
      noData: {
        text: 'Loading data...',
        align: 'center',
        verticalAlign: 'middle',
        style: {
          fontSize: '16px',
        },
      },
    },
    stroke: {
      curve: 'straight',
      width: 2,
    },
    xaxis: {
      type: 'datetime',
      labels: {
        datetimeUTC: false,
        rotate: 0,
        formatter: (value: string) => formatChartAxisTimestamp(value, timezone, includeDate),
      },
    },
    tooltip: {
      x: {
        formatter: (value: number) => formatCsvTimestamp(value, timezone),
      },
      y: {
        formatter: (value: number) => Number(value).toFixed(2),
      },
    },
    yaxis: [
      {
        show: isShown('Battery Level'),
        seriesName: 'Battery Level',
        title: {
          text: 'Battery Level (%)',
          style: { color: '#2E93fA' },
        },
        min: 0,
        max: 100,
        tickAmount: 5,
        decimalsInFloat: 0,
        labels: {
          formatter: (value: number) => String(Math.round(value)),
          style: { colors: '#2E93fA' },
        },
      },
      {
        show: isShown('Runtime'),
        seriesName: 'Runtime',
        opposite: true,
        title: {
          text: 'Runtime (min)',
          style: { color: '#66DA26' },
        },
        min: 0,
        labels: {
          formatter: (value: number) => String(Math.round(value)),
          style: { colors: '#66DA26' },
        },
      },
      {
        show: isShown('Voltage'),
        seriesName: 'Voltage',
        opposite: true,
        title: {
          text: 'Voltage (V)',
          style: { color: '#FF9800' },
        },
        min: 0,
        tickAmount: 5,
        labels: {
          formatter: (value: number) => String(Math.round(value)),
          style: { colors: '#FF9800' },
        },
      },
    ].filter((axis) => axis.show),
    legend: {
      horizontalAlign: 'center',
    },
  }
}
