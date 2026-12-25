/**
 * Measurement trends.
 *
 * Shows every measurement the UPS reports for the given groups, with extremes and a chart per group.
 */

import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'

import { LegacyApexChart } from '../../components/LegacyApexChart'
import type { PeriodSelection } from '../../components/PeriodToolbar'
import { getDeviceTrends, type DeviceTrend, type TrendGroup } from '../../lib/api/device'
import {
  formatChartAxisTimestamp,
  formatCsvTimestamp,
  spansMultipleLocalDates,
} from '../../lib/utils/chartDateTime'

const COLORS = ['#2E93fA', '#66DA26', '#FF9800', '#E91E63', '#06B6D4', '#A855F7', '#F59E0B', '#64748B']

const GROUP_TITLES: Record<TrendGroup, string> = {
  voltage: 'Voltage',
  current: 'Current',
  frequency: 'Frequency',
  power: 'Power',
  load: 'Load',
  efficiency: 'Efficiency',
  temperature: 'Temperature',
  humidity: 'Humidity',
}

type DeviceTrendsPanelProps = {
  groups: TrendGroup[]
  period: PeriodSelection
  timezone: string
  targetId: number | null
}

function formatValue(value: number | null, unit: string): string {
  return value === null ? '-' : `${value.toFixed(Math.abs(value) < 10 ? 2 : 1)} ${unit}`
}

function TrendCard({ group, metrics, timezone }: { group: TrendGroup; metrics: DeviceTrend[]; timezone: string }) {
  const unit = metrics[0].unit
  const series = useMemo(
    () => metrics.map((metric) => ({
      name: metric.label,
      data: metric.series.map((point) => ({ x: point.timestamp, y: point.value })),
    })),
    [metrics],
  )
  const options = useMemo(() => {
    const withDates = spansMultipleLocalDates(series.flatMap((item) => item.data.map((point) => point.x)), timezone)
    return {
      chart: {
        type: 'line',
        height: 260,
        animations: { enabled: false },
        toolbar: {
          show: true,
          export: { csv: { categoryFormatter: (value: number) => formatCsvTimestamp(value, timezone) } },
        },
      },
      stroke: { curve: 'straight', width: 2 },
      colors: metrics.map((_, index) => COLORS[index % COLORS.length]),
      legend: { show: true, position: 'top' },
      xaxis: {
        type: 'datetime',
        labels: {
          datetimeUTC: false,
          formatter: (value: string) => formatChartAxisTimestamp(value, timezone, withDates),
        },
      },
      yaxis: { labels: { formatter: (value: number) => (Number.isFinite(value) ? value.toFixed(1) : '') } },
      tooltip: {
        x: { formatter: (value: number) => formatCsvTimestamp(value, timezone) },
        y: { formatter: (value: number) => formatValue(value, unit) },
      },
    }
  }, [metrics, series, timezone, unit])

  return (
    <article className="chart_card">
      <div className="chart_header">
        <h2>{GROUP_TITLES[group]}</h2>
        <p className="chart_subtitle">All values reported by the UPS</p>
      </div>
      {series.some((item) => item.data.length > 1) ? (
        <div className="trend_chart">
          <LegacyApexChart options={options} series={series} style={{ height: '100%', width: '100%' }} />
        </div>
      ) : (
        <p className="card_subtitle">Not enough samples in this period for a chart.</p>
      )}
      <div className="trend_table_wrap">
        <table className="trend_table">
          <thead>
            <tr>
              <th>Measurement</th>
              <th>Now</th>
              <th>Min</th>
              <th>Average</th>
              <th>Max</th>
            </tr>
          </thead>
          <tbody>
            {metrics.map((metric) => (
              <tr key={metric.key}>
                <td>{metric.label}</td>
                <td>{formatValue(metric.current, metric.unit)}</td>
                <td>{formatValue(metric.min, metric.unit)}</td>
                <td>{formatValue(metric.avg, metric.unit)}</td>
                <td>{formatValue(metric.max, metric.unit)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </article>
  )
}

export function DeviceTrendsPanel({ groups, period, timezone, targetId }: DeviceTrendsPanelProps) {
  const { data: metrics } = useQuery({
    queryKey: ['device', 'trends', targetId, groups, period],
    queryFn: () => getDeviceTrends(groups, period, targetId),
    refetchInterval: 15_000,
  })
  const sections = groups
    .map((group) => ({ group, metrics: (metrics ?? []).filter((metric) => metric.group === group) }))
    .filter((section) => section.metrics.length > 0)

  if (sections.length === 0) {
    return null
  }
  return (
    <div className="charts_grid charts_grid--two">
      {sections.map((section) => (
        <TrendCard key={section.group} group={section.group} metrics={section.metrics} timezone={timezone} />
      ))}
    </div>
  )
}
