import type { Prediction, Trend } from '../services/analyticsApi'
import { percent } from '../services/analyticsApi'

export function OccupancyChart({ history, predictions = [] }: { history: Trend[]; predictions?: Prediction[] }) {
  const past = history.filter(p => p.percentage != null).map(p => ({ at: Date.parse(p.at), value: p.percentage as number }))
  const future = predictions.map(p => ({ at: Date.parse(p.at), value: p.percentage }))
  const all = [...past, ...future]
  if (!all.length) return <div className="empty-area"><h3>No occupancy observations</h3><p>No confirmed values in this period.</p></div>
  const min = Math.min(...all.map(p => p.at))
  const max = Math.max(...all.map(p => p.at))
  const x = (at: number) => 48 + (at - min) / (max - min || 1) * 620
  const y = (value: number) => 190 - value / 100 * 160
  const points = (list: typeof past) => list.map(p => x(p.at) + ',' + y(p.value)).join(' ')
  const forecastLine = past.length && future.length ? [past[past.length - 1], ...future] : future
  const label = (at: number) => new Date(at).toISOString().slice(5, 16).replace('T', ' ')
  return <div className="occupancy-chart">
    <svg viewBox="0 0 700 225" role="img" aria-label="Occupancy percentage over time in UTC">
      {[0, 25, 50, 75, 100].map(n => <g key={n}>
        <line x1="48" y1={y(n)} x2="668" y2={y(n)} stroke="var(--border)" />
        <text x="40" y={y(n) + 4} textAnchor="end" fill="var(--muted)" fontSize="11">{n}%</text>
      </g>)}
      <polyline points={points(past)} fill="none" stroke="var(--accent)" strokeWidth="2.5" />
      {past.map((p, i) => <circle key={i} cx={x(p.at)} cy={y(p.value)} r="3" fill="var(--accent)">
        <title>{label(p.at)} UTC · {percent(p.value)}</title></circle>)}
      <polyline points={points(forecastLine)} fill="none" stroke="#b26b16" strokeWidth="2.5" strokeDasharray="7 5" />
      {future.map((p, i) => <circle key={i} cx={x(p.at)} cy={y(p.value)} r="4" fill="#b26b16">
        <title>{label(p.at)} UTC · estimated {percent(p.value)}</title></circle>)}
      <text x="48" y="216" fontSize="11" fill="var(--muted)">{label(min)}</text>
      <text x="668" y="216" textAnchor="end" fontSize="11" fill="var(--muted)">{label(max)} UTC</text>
    </svg>
    <p className="help-text"><span className="chart-key observed" /> Observed
      {future.length > 0 && <> <span className="chart-key forecast" /> Forecast estimate</>}</p>
  </div>
}
