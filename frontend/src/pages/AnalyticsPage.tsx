import { useEffect, useState } from 'react'
import { analyticsApi, percent, type FacilityAnalytics, type Trend } from '../services/analyticsApi'
import { OccupancyChart } from '../components/OccupancyChart'
import { BusyHours } from '../components/BusyHours'
import { SensorHealthPanel } from '../components/SensorHealthPanel'

const sources: Record<string, string> = { facility_counts: 'imported data and map updates', slot_records: 'bay records', recorded_video: 'photo and video analysis' }
function dateString(date: Date) { return date.toISOString().slice(0, 10) }
function initial() {
  const now = new Date()
  return { start: dateString(new Date(now.getTime() - 29 * 86400000)), end: dateString(now) }
}
function bounds(range: { start: string; end: string }) {
  return [range.start + 'T00:00:00Z', new Date(Date.parse(range.end + 'T00:00:00Z') + 86400000).toISOString()] as const
}
export function AnalyticsPage() {
  const [draft, setDraft] = useState(initial)
  const [range, setRange] = useState(initial)
  const [facilities, setFacilities] = useState<FacilityAnalytics[]>([])
  const [selected, setSelected] = useState('')
  const [period, setPeriod] = useState<'hour' | 'day' | 'week'>('day')
  const [points, setPoints] = useState<Trend[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [historyError, setHistoryError] = useState('')
  const [historyLoading, setHistoryLoading] = useState(false)
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError('')
    const [start, end] = bounds(range)
    analyticsApi.overview(start, end, controller.signal).then(data => {
      if (controller.signal.aborted) return
      setFacilities(data.facilities)
      setSelected(old => data.facilities.some(f => String(f.facility_id) === old) ? old :
        data.facilities[0] ? String(data.facilities[0].facility_id) : '')
    }).catch(e => { if (!controller.signal.aborted) { setError(e.message); setFacilities([]); setSelected('') } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [range, retry])
  useEffect(() => {
    if (!selected) { setPoints([]); setHistoryLoading(false); return }
    const controller = new AbortController()
    setHistoryLoading(true); setHistoryError(''); setPoints([])
    const [start, end] = bounds(range)
    analyticsApi.history(Number(selected), start, end, period, controller.signal).then(data => {
      if (!controller.signal.aborted) setPoints(data.points)
    }).catch(e => { if (!controller.signal.aborted) setHistoryError(e.message) })
      .finally(() => { if (!controller.signal.aborted) setHistoryLoading(false) })
    return () => controller.abort()
  }, [selected, range, period, retry])
  const facility = facilities.find(f => String(f.facility_id) === selected)
  return <>
    <div className="page-heading"><div className="eyebrow section-eyebrow">HISTORICAL OPERATIONS</div>
      <h1>Parking analytics</h1><p>Review recorded occupancy observations by facility. All periods use UTC.</p></div>
    <section className="panel register-panel">
      <form className="form-grid" onSubmit={e => { e.preventDefault(); setRange({ ...draft }) }}>
        <label>Start date (UTC)<input type="date" required value={draft.start} onChange={e => setDraft({ ...draft, start: e.target.value })} /></label>
        <label>End date (UTC)<input type="date" required min={draft.start} value={draft.end} onChange={e => setDraft({ ...draft, end: e.target.value })} /></label>
        <button className="primary-button">Apply dates</button>
      </form>
    </section>
    {loading && <p role="status">Loading analytics…</p>}
    {error && <div className="notice error" role="alert">{error} <button className="text-button" onClick={() => setRetry(n => n + 1)}>Retry</button></div>}
    {!loading && !error && !facilities.length && <div className="panel workspace-empty"><h2>No facilities registered</h2></div>}
    {facility && !error && <>
      <section className="panel register-panel">
        <label className="analytics-label">Facility<select value={selected} onChange={e => setSelected(e.target.value)}>
          {facilities.map(f => <option key={f.facility_id} value={f.facility_id}>{f.facility_name}</option>)}</select></label>
        <div className="analytics-kpis">
          {[
            ['Capacity', facility.capacity ?? '—'],
            ['Latest available', facility.latest?.available ?? '—'],
            ['Latest occupied', facility.latest?.occupied ?? '—'],
            ['Uncertain', facility.latest?.uncertain ?? '—'],
            ['Observed occupancy', percent(facility.latest?.percentage)],
          ].map(([label, value]) => <div className="panel" key={label}><span>{label}</span><strong>{value}</strong></div>)}
        </div>
        <p className="help-text">{facility.latest ? 'Latest observation: ' + new Date(facility.latest.at).toLocaleString() +
          ' · ' + (sources[facility.source ?? ''] ?? facility.source) + '.' : 'No valid observations in this date range.'} Occupancy excludes uncertain bays.</p>
      </section>
      <section className="panel register-panel">
        <div className="heading-row"><h2>Occupancy history</h2>
          <select aria-label="Trend period" value={period} onChange={e => setPeriod(e.target.value as typeof period)}>
            <option value="hour">Hourly</option><option value="day">Daily</option><option value="week">Weekly</option>
          </select></div>
        {historyLoading ? <p role="status">Loading history…</p> : historyError ?
          <div className="notice error" role="alert">{historyError}</div> : <OccupancyChart history={points} />}
        <p className="help-text">{facility.peak ? 'Peak hour across at least three days: ' +
          String(facility.peak.hour_utc).padStart(2, '0') + ':00 UTC · ' + percent(facility.peak.percentage)
          : 'Peak periods need observations in the same hour on at least three days.'}</p>
      </section>
    </>}
    {facility && !error && facility.observation_count > 0 && <BusyHours facilityId={facility.facility_id} bounds={bounds(range)} />}
    {!error && facilities.length > 0 && <section className="panel register-panel">
      <h2>Facility comparison</h2>
      <div className="recording-list">{facilities.map(f => <div className="recording-row" key={f.facility_id}>
        <span>{f.facility_name} · {f.observation_count} observations</span><strong>{percent(f.latest?.percentage)}</strong>
      </div>)}</div>
    </section>}
    {facility && <SensorHealthPanel facilityId={facility.facility_id} />}
  </>
}
