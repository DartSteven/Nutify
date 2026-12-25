/** Energy, cost, load and emissions of the current and previous calendar periods. */

import { useQuery } from '@tanstack/react-query'

import { getEnergyComparisons } from '../../lib/api/energy'
import { formatCo2, formatMoney } from '../../lib/utils/amounts'

const PERIOD_LABELS: Record<string, string> = {
  today: 'Today',
  yesterday: 'Yesterday',
  this_week: 'This week',
  last_week: 'Last week',
  this_month: 'This month',
  last_month: 'Last month',
  this_year: 'This year',
  last_year: 'Last year',
}

export function EnergyComparisonPanel({ targetId }: { targetId: number | null }) {
  const { data } = useQuery({
    queryKey: ['energy', 'comparisons', targetId],
    queryFn: () => getEnergyComparisons(targetId),
    refetchInterval: 120_000,
  })
  if (!data?.periods.some((period) => period.has_data)) {
    return null
  }

  return (
    <article className="chart_card">
      <div className="chart_header">
        <h2>Period Comparison</h2>
        <p className="chart_subtitle">Totals for the current and previous calendar periods</p>
      </div>
      <div className="trend_table_wrap">
        <table className="trend_table">
          <thead>
            <tr>
              <th>Period</th>
              <th>Energy</th>
              <th>Cost</th>
              <th>Average Load</th>
              <th>CO₂</th>
            </tr>
          </thead>
          <tbody>
            {data.periods.map((period) => (
              <tr key={period.key} title={`${period.from} - ${period.to}`}>
                <td>{PERIOD_LABELS[period.key] ?? period.key}</td>
                <td>{period.has_data ? `${(period.energy_wh / 1000).toFixed(period.energy_wh < 1000 ? 3 : 2)} kWh` : '-'}</td>
                <td>{period.has_data ? formatMoney(period.cost, data.currency_symbol) : '-'}</td>
                <td>{period.avg_load === null ? '-' : `${period.avg_load.toFixed(1)}%`}</td>
                <td>{period.has_data ? formatCo2(period.co2_kg) : '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </article>
  )
}
