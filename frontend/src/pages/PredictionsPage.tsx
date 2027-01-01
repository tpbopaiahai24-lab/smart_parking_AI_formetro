import { useEffect, useState } from 'react'
import { cameraApi } from '../services/cameraApi'
import { analyticsApi, percent, type Evaluation, type Forecast } from '../services/analyticsApi'
import type { Facility } from '../types/camera'
import { OccupancyChart } from '../components/OccupancyChart'

export function PredictionsPage() {
  const [facilities, setFacilities] = useState<Facility[]>([])
  const [selected, setSelected] = useState('')
  const [floor, setFloor] = useState('')
  const [floors, setFloors] = useState<string[]>([])
  const [forecast, setForecast] = useState<Forecast | null>(null)
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [evalError, setEvalError] = useState('')
  useEffect(() => {
    const c = new AbortController()
    cameraApi.facilities(c.signal).then(rows => {
      if (!c.signal.aborted) { setFacilities(rows); setSelected(rows[0] ? String(rows[0].id) : '') }
    }).catch(e => { if (!c.signal.aborted) setError(e.message) })
      .finally(() => { if (!c.signal.aborted) setLoading(false) })
    return () => c.abort()
  }, [])
  useEffect(() => {
    if (!selected) { setFloors([]); setFloor(''); return }
    const c = new AbortController()
    cameraApi.zones(c.signal).then(zones => {
      if (c.signal.aborted) return
      const values = [...new Set(zones.filter(z => z.facility_id === Number(selected)).map(z => z.floor))].sort()
      setFloors(values); setFloor(old => values.includes(old) ? old : '')
    }).catch(() => { if (!c.signal.aborted) { setFloors([]); setFloor('') } })
    return () => c.abort()
  }, [selected])
  useEffect(() => {
    if (!selected) return
    const c = new AbortController()
    setLoading(true); setError(''); setEvalError(''); setForecast(null); setEvaluation(null)
    analyticsApi.forecast(Number(selected), c.signal, floor || undefined).then(f => { if (!c.signal.aborted) setForecast(f) })
      .catch(e => { if (!c.signal.aborted) setError(e.message) })
      .finally(() => { if (!c.signal.aborted) setLoading(false) })
    analyticsApi.evaluation(Number(selected), c.signal, floor || undefined).then(e => { if (!c.signal.aborted) setEvaluation(e) })
      .catch(e => { if (!c.signal.aborted) setEvalError(e.message) })
    return () => c.abort()
  }, [selected, floor])
  return <>
    <div className="page-heading"><div className="eyebrow section-eyebrow">FORECASTING</div>
      <h1>Availability forecasts</h1><p>Estimated future occupancy based on comparable historical observations.</p></div>
    <section className="panel register-panel">
      <label className="analytics-label">Facility<select value={selected} onChange={e => setSelected(e.target.value)}>
        <option value="" disabled>Select a facility</option>
        {facilities.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}</select></label>
      <label className="analytics-label">Floor<select value={floor} onChange={e => setFloor(e.target.value)}>
        <option value="">All floors</option>{floors.map(f => <option key={f} value={f}>{f}</option>)}</select></label>
      {loading && <p role="status">Loading forecasts…</p>}
      {error && <div className="notice error" role="alert">{error}</div>}
      {!loading && !error && !facilities.length && <p className="help-text">No facilities registered.</p>}
    </section>
    {forecast && <>
      <section className="panel register-panel"><h2>Forecast methodology</h2><p>{forecast.methodology}</p>
        <p className="help-text">Data sufficiency · {forecast.quality.samples} comparable observations across {forecast.quality.days} UTC days</p>
        {forecast.status === 'insufficient_data' && <div className="notice neutral"><div><strong>Insufficient data</strong>
          <ul>{forecast.quality.reasons.map(r => <li key={r}>{r}</li>)}</ul></div></div>}
        <div className="analytics-kpis">{[30, 60, 120].map(h => {
          const p = forecast.predictions.find(v => v.horizon_minutes === h)
          const w = forecast.weather_context?.find(v => v.horizon_minutes === h)
          return <div className="panel" key={h}><span>In {h} minutes · estimate</span><strong>{percent(p?.percentage)}</strong>
            <small>Available capacity {p?.available_estimate == null ? '—' : p.available_estimate.toFixed(1)}</small>
            <small>80% historical range {p?.available_low_estimate == null || p.available_high_estimate == null ? '—'
              : `${p.available_low_estimate.toFixed(0)}–${p.available_high_estimate.toFixed(0)} bays`}</small>
            {w && <small>Weather {w.temperature_c == null ? '—' : `${w.temperature_c.toFixed(1)}°C`}
              {' · rain '}{w.precipitation_mm == null ? '—' : `${w.precipitation_mm.toFixed(1)} mm`}</small>}</div>
        })}</div>
        {forecast.weather_note && <p className="help-text">{forecast.weather_note}</p>}
      </section>
      <section className="panel register-panel"><h2>Observed and forecast occupancy</h2>
        <OccupancyChart history={forecast.history.slice(-24)} predictions={forecast.predictions} />
      </section>
      <section className="panel register-panel"><h2>How accurate has it been here?</h2>
        {evalError && <div className="notice error" role="alert">{evalError}</div>}
        {evaluation ? <>
          <p className="help-text">{evaluation.split} Error units are percentage points.</p>
          <div className="recording-list">{evaluation.horizons.map(h => <div className="recording-row" key={h.horizon_minutes}>
            <span>{h.horizon_minutes} min · {h.samples} pairs</span>
            {h.selected && h.moving_average && h.persistence ? <span><strong>This forecast is off by {h.selected.mae.toFixed(1)}</strong> on average
              {' · '}assuming no change {h.persistence.mae.toFixed(1)}{' · '}recent average {h.moving_average.mae.toFixed(1)}</span>
              : <span>Insufficient evaluation data</span>}
          </div>)}</div>
        </> : !evalError && <p role="status">Loading evaluation…</p>}
      </section>
    </>}
  </>
}
