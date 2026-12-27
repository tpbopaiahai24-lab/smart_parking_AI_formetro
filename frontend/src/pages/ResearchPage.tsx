import { useEffect, useState } from 'react'
import { apiUrl } from '../services/api'

type Summary = {
  simulations: {
    search: Record<string, { drivers: number; mean_search_minutes: number; mean_distance_km: number; failed_arrival_rate: number }>
    fair_assignment: { drivers: number; available_bays: number; unique_bays_assigned: number; total_cost: number }
    pricing: { days: number; capacity: number; assumed_demand_elasticity: number; fixed_price_mean_occupancy: number; dynamic_price_mean_occupancy: number; fixed_price_over_capacity_days: number; dynamic_price_over_capacity_days: number; fixed_price_mean_revenue: number; dynamic_price_mean_revenue: number; dynamic_price_mean_rate: number }
    notice: string
  }
  melbourne: { street: string; year: number; sample_count: number; observed_bays: number; source_records_scanned: number; models: Record<string, string | number>[]; notice: string }
  camera_robustness: { conditions: string[]; notice: string }
}

function label(key: string) {
  return key === 'without_recommender' ? 'Without recommender' : 'With recommender'
}
function metric(row: Record<string, string | number>, key: string) {
  return Number(row[key]).toFixed(2)
}

export function ResearchPage() {
  const [data, setData] = useState<Summary | null>(null)
  const [error, setError] = useState('')
  const [drivers, setDrivers] = useState(500)
  const [elasticity, setElasticity] = useState(.35)
  const [capacity, setCapacity] = useState(100)
  useEffect(() => {
    const c = new AbortController()
    setError('')
    fetch(apiUrl(`/api/v1/research/summary?drivers=${drivers}&elasticity=${elasticity}&capacity=${capacity}`), { signal: c.signal })
      .then(async response => { if (!response.ok) throw new Error('Could not load experiment summary.'); return response.json() as Promise<Summary> })
      .then(value => { if (!c.signal.aborted) setData(value) })
      .catch(reason => { if (!c.signal.aborted) setError(reason instanceof Error ? reason.message : 'Could not load experiments.') })
    return () => c.abort()
  }, [drivers, elasticity, capacity])
  return <>
    <div className="page-heading"><div className="eyebrow section-eyebrow">RESEARCH</div>
      <h1>Experiments and real data</h1><p>Reproducible simulations and the Melbourne sensor holdout, with assumptions shown alongside results.</p></div>
    <section className="panel register-panel">
      <div className="heading-row"><h2>Parking search simulation</h2>
        <label className="analytics-label">Drivers<select value={drivers} onChange={event => setDrivers(Number(event.target.value))}>
          {[100, 250, 500, 1000, 2500, 5000].map(value => <option key={value}>{value}</option>)}
        </select></label></div>
      <div className="form-grid">
        <label>Pricing capacity<select value={capacity} onChange={e => setCapacity(Number(e.target.value))}>{[50, 100, 200, 500].map(n => <option key={n}>{n}</option>)}</select></label>
        <label>Assumed price elasticity<select value={elasticity} onChange={e => setElasticity(Number(e.target.value))}>{[0.1, 0.35, 0.6, 1].map(n => <option key={n} value={n}>{n.toFixed(2)}</option>)}</select></label>
      </div>
      {error && <div className="notice error" role="alert">{error}</div>}
      {!data && !error && <p role="status">Loading experiment summary…</p>}
      {data && <>
        <div className="analytics-kpis">{Object.entries(data.simulations.search).map(([key, value]) =>
          <div className="panel" key={key}><span>{label(key)}</span><strong>{value.mean_search_minutes} min</strong>
            <small>Distance {value.mean_distance_km} km · failed arrivals {(100 * value.failed_arrival_rate).toFixed(1)}%</small></div>)}</div>
        <p className="help-text">{data.simulations.notice}</p>
        <div className="recording-list">
          <div className="recording-row"><span>Fair assignment · unique bays</span><strong>{data.simulations.fair_assignment.unique_bays_assigned}/{data.simulations.fair_assignment.drivers}</strong></div>
          <div className="recording-row"><span>Pricing · mean occupancy</span><strong>{(100 * data.simulations.pricing.fixed_price_mean_occupancy).toFixed(1)}% fixed · {(100 * data.simulations.pricing.dynamic_price_mean_occupancy).toFixed(1)}% dynamic</strong></div>
          <div className="recording-row"><span>Pricing · full-capacity days</span><strong>{data.simulations.pricing.fixed_price_over_capacity_days} fixed · {data.simulations.pricing.dynamic_price_over_capacity_days} dynamic</strong></div>
          <div className="recording-row"><span>Pricing · mean daily revenue (assumed units)</span><strong>{data.simulations.pricing.fixed_price_mean_revenue.toFixed(2)} fixed · {data.simulations.pricing.dynamic_price_mean_revenue.toFixed(2)} dynamic</strong></div>
        </div>
        <p className="help-text">Price elasticity and demand are simulation assumptions. This does not set or charge real parking prices.</p>
      </>}
    </section>
    {data && <section className="panel register-panel"><h2>Melbourne · {data.melbourne.street} · {data.melbourne.year}</h2>
      <p>{data.melbourne.sample_count.toLocaleString()} ten-minute occupancy samples · {data.melbourne.observed_bays} event-observed bays · {data.melbourne.source_records_scanned.toLocaleString()} source events scanned.</p>
      <div className="table-wrap"><table><thead><tr><th>Model</th><th>MAE 10m</th><th>MAE 20m</th><th>MAE 30m</th></tr></thead>
        <tbody>{data.melbourne.models.map(row => <tr key={String(row.Model)}><th>{row.Model}</th>
          <td>{metric(row, 'MAE 10m')}</td><td>{metric(row, 'MAE 20m')}</td><td>{metric(row, 'MAE 30m')}</td></tr>)}</tbody></table></div>
      <p className="help-text">{data.melbourne.notice} Exam-day labels were unavailable. These results are from one street, not a citywide or garage evaluation. Weather remains forecast context in the live app.</p>
    </section>}
    {data && <section className="panel register-panel"><h2>Camera robustness scope</h2>
      <p>Generated-scene stress conditions: {data.camera_robustness.conditions.join(', ')}.</p>
      <p className="help-text">{data.camera_robustness.notice}</p>
    </section>}
  </>
}
