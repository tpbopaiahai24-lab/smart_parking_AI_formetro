import { useEffect, useState } from 'react'
import { allocateBatch, evaluateRecommendations, type BatchAllocation, type Preferences, type Recommendation } from '../services/recommendationApi'
import { percent } from '../services/analyticsApi'

const defaults: Preferences = { accessibility_required: false }
const value = (n: number | null) => n == null ? '—' : n.toString()

function FacilityCard({ item }: { item: Recommendation }) {
  return <article className="panel register-panel">
    <div className="heading-row"><div><h2>{item.name}</h2><p className="help-text">{item.address}</p></div>
      <span className={'recommendation-badge ' + (item.recommended ? 'recommended' : '')}>
        {item.recommended ? 'Recommended' : 'Not recommended'}</span></div>
    {item.description && <p>{item.description}</p>}
    <p className="help-text">Availability: {item.availability} · Access: {item.access_type.replace(/_/g, ' ')}
      {' · '}Category: {item.parking_category ?? 'unknown'} · Accessibility: {item.accessible == null ? 'unknown' : item.accessible ? 'yes' : 'no'}</p>
    <div className="analytics-kpis">
      <div className="panel"><span>Registered capacity</span><strong>{value(item.capacity)}</strong></div>
      <div className="panel"><span>Confirmed available</span><strong>{value(item.confirmed_available)}</strong></div>
      <div className="panel"><span>Matching available</span><strong>{value(item.compatible_available)}</strong></div>
      <div className="panel"><span>Observed occupancy</span><strong>{percent(item.occupancy_percentage)}</strong></div>
    </div>
    <p className="help-text">Estimated available: {value(item.estimated_available)} ·
      {' '}Uncertain: {value(item.uncertain)} · Unknown: {value(item.unknown_spaces)}</p>
    <p className="help-text">Last observation: {item.last_updated ? new Date(item.last_updated).toLocaleString() : 'No usable timestamp'}</p>
    <ul className="recommendation-reasons">{item.reasons.map(r => <li key={r}>{r}</li>)}</ul>
    {item.forecasts.length > 0 ? <p className="help-text">Supplementary occupancy estimates ·
      {' '}{item.forecasts.map(f => f.horizon_minutes + ' min: ' + percent(f.percentage)).join(' · ')}</p>
      : <p className="help-text">{item.forecast_note}</p>}
    {item.arrival_note && <p className="help-text">ETA {item.estimated_arrival_minutes == null ? '—' : `${item.estimated_arrival_minutes} min`}
      {' · '}Expected free bays {item.arrival_available_estimate == null ? '—' : item.arrival_available_estimate.toFixed(0)}
      {' · '}{item.arrival_note}</p>}
  </article>
}

export function RecommendationsPage() {
  const [vehicle, setVehicle] = useState('')
  const [preferred, setPreferred] = useState('')
  const [category, setCategory] = useState('')
  const [destinationLat, setDestinationLat] = useState('')
  const [destinationLon, setDestinationLon] = useState('')
  const [arrival, setArrival] = useState<{ latitude: number; longitude: number }>()
  const [accessible, setAccessible] = useState(false)
  const [preferences, setPreferences] = useState<Preferences>(defaults)
  const [items, setItems] = useState<Recommendation[]>([])
  const [options, setOptions] = useState<Recommendation[]>([])
  const [ranking, setRanking] = useState('')
  const [freshness, setFreshness] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const [vehicleIdsText, setVehicleIdsText] = useState('')
  const [allocationFacility, setAllocationFacility] = useState('')
  const [allocation, setAllocation] = useState<BatchAllocation | null>(null)
  const [allocationError, setAllocationError] = useState('')
  const [allocating, setAllocating] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    const refresh = () => {
      evaluateRecommendations(preferences, controller.signal, arrival).then(data => {
        if (controller.signal.aborted) return
        setItems(data.items); setOptions(data.items); setRanking(data.ranking)
        setFreshness(data.freshness_minutes); setError('')
      }).catch(e => {
        if (!controller.signal.aborted) { setError(e.message); setItems([]); setFreshness(null) }
      }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    }
    setLoading(true); setItems([]); refresh()
    const timer = window.setInterval(refresh, 60000)
    return () => { controller.abort(); window.clearInterval(timer) }
  }, [preferences, retry, arrival])
  const recommended = items.filter(i => i.recommended)
  const others = items.filter(i => !i.recommended)
  return <>
    <div className="page-heading"><div className="eyebrow section-eyebrow">PARKING GUIDANCE</div>
      <h1>Parking recommendations</h1><p>Compare facilities using recent confirmed observations and suitability.</p></div>
    <section className="panel register-panel">
      <h2>Preferences</h2>
      <form className="form-grid" onSubmit={e => {
        e.preventDefault()
        setPreferences({ vehicle_type: vehicle.trim() || undefined, preferred_facility_id: preferred ? Number(preferred) : undefined,
          accessibility_required: accessible, parking_category: category.trim() || undefined })
        setArrival(destinationLat !== '' && destinationLon !== ''
          ? { latitude: Number(destinationLat), longitude: Number(destinationLon) } : undefined)
      }}>
        <label>Vehicle type<input maxLength={50} value={vehicle} onChange={e => setVehicle(e.target.value)} placeholder="Match registered slot type" /></label>
        <label>Preferred facility<select value={preferred} onChange={e => setPreferred(e.target.value)}>
          <option value="">No preference</option>{options.map(f => <option key={f.facility_id} value={f.facility_id}>{f.name}</option>)}
        </select></label>
        <label>Parking category<input maxLength={50} value={category} onChange={e => setCategory(e.target.value)} placeholder="Optional category" /></label>
        <label>Destination latitude (optional)<input type="number" min="-90" max="90" step="any" value={destinationLat}
          onChange={e => setDestinationLat(e.target.value)} placeholder="e.g. -37.8136" /></label>
        <label>Destination longitude (optional)<input type="number" min="-180" max="180" step="any" value={destinationLon}
          onChange={e => setDestinationLon(e.target.value)} placeholder="e.g. 144.9631" /></label>
        <label className="checkbox-label"><input type="checkbox" checked={accessible} onChange={e => setAccessible(e.target.checked)} /> Accessibility required</label>
        <button className="primary-button" type="submit">Evaluate facilities</button>
      </form>
    </section>
    {loading && <p role="status">Loading recommendations…</p>}
    {error && <div className="notice error" role="alert">{error}
      <button className="text-button" onClick={() => setRetry(n => n + 1)}>Retry</button></div>}
    {!loading && !error && <>
      <section className="panel register-panel"><h2>Recommended facilities</h2>
        <p className="help-text">{ranking} Observations expire after {freshness} minutes.</p>
        {!recommended.length && <div className="empty-area"><h3>No confidently recommended facilities</h3>
          <p>Review the explanations below. Only fresh confirmed public availability qualifies.</p></div>}
      </section>
      <section className="panel register-panel"><h2>Assign bays to arriving vehicles</h2>
        <p className="help-text">This atomically assigns fresh, manually confirmed bays and opens parking sessions so concurrent batches cannot receive the same slot.</p>
        <form className="form-grid" onSubmit={async event => {
          event.preventDefault(); setAllocating(true); setAllocationError(''); setAllocation(null)
          const ids = vehicleIdsText.split(',').map(x => Number(x.trim()))
          try { setAllocation(await allocateBatch(Number(allocationFacility), ids)) }
          catch (e) { setAllocationError(e instanceof Error ? e.message : 'Bay allocation failed.') }
          finally { setAllocating(false) }
        }}>
          <label>Facility<select required value={allocationFacility} onChange={e => setAllocationFacility(e.target.value)}>
            <option value="">Select facility</option>{options.filter(f => f.access_type === 'public').map(f =>
              <option key={f.facility_id} value={f.facility_id}>{f.name}</option>)}</select></label>
          <label>Vehicle IDs (comma separated)<input required value={vehicleIdsText} onChange={e => setVehicleIdsText(e.target.value)} placeholder="e.g. 12, 13, 14" /></label>
          <button className="primary-button" disabled={allocating || !allocationFacility}>{allocating ? 'Assigning…' : 'Assign unique bays'}</button>
        </form>
        {allocationError && <div className="notice error" role="alert">{allocationError}</div>}
        {allocation && <div className="recording-list">{allocation.assignments.map(a => <div className="recording-row" key={a.vehicle_id}>
          <span>Vehicle {a.vehicle_id}</span><span>Floor {a.floor} · bay {a.slot_code}</span></div>)}</div>}
      </section>
      {recommended.map(f => <FacilityCard key={f.facility_id} item={f} />)}
      {others.length > 0 && <section className="panel register-panel"><h2>Other facilities</h2>
        <p className="help-text">These facilities do not meet the current recommendation requirements.</p></section>}
      {others.map(f => <FacilityCard key={f.facility_id} item={f} />)}
      {!items.length && <p className="help-text">No facilities are available for public evaluation.</p>}
    </>}
  </>
}
