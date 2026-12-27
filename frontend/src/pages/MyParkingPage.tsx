import { useEffect, useState, type FormEvent } from 'react'
import { cameraApi, errorMessage } from '../services/cameraApi'
import { completeLocation, createLocation, deleteLocation, filterLocations, loadLocations, localDateTime, type ParkingLocation } from '../services/localParking'
import type { Facility, ParkingSlot, ParkingZone } from '../types/camera'
import { LocalCarFinder } from '../components/LocalCarFinder'

type Catalog = { facilities: Facility[]; zones: ParkingZone[]; slots: ParkingSlot[] }

export function MyParkingPage() {
  const [catalog, setCatalog] = useState<Catalog>({ facilities: [], zones: [], slots: [] })
  const [loading, setLoading] = useState(true)
  const [catalogError, setCatalogError] = useState('')
  const [reload, setReload] = useState(0)
  const [records, setRecords] = useState<ParkingLocation[]>([])
  const [recordError, setRecordError] = useState('')
  const [recordsLoading, setRecordsLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [recordReload, setRecordReload] = useState(0)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [facility, setFacility] = useState('')
  const [zone, setZone] = useState('')
  const [slot, setSlot] = useState('')
  const [nickname, setNickname] = useState('')
  const [notes, setNotes] = useState('')
  const [started, setStarted] = useState(() => localDateTime(new Date()))
  const [filterFacility, setFilterFacility] = useState('')
  const [search, setSearch] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    setRecordsLoading(true)
    setRecordError('')
    loadLocations(controller.signal)
      .then(items => { if (!controller.signal.aborted) setRecords(items) })
      .catch(e => { if (!controller.signal.aborted) { setRecords([]); setRecordError(errorMessage(e)) } })
      .finally(() => { if (!controller.signal.aborted) setRecordsLoading(false) })
    return () => controller.abort()
  }, [recordReload])
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setCatalogError('')
    Promise.all([cameraApi.facilities(controller.signal), cameraApi.zones(controller.signal), cameraApi.slots(controller.signal)])
      .then(([facilities, zones, slots]) => { if (!controller.signal.aborted) setCatalog({ facilities, zones, slots }) })
      .catch(e => { if (!controller.signal.aborted) setCatalogError(errorMessage(e)) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [reload])

  const labelFacility = (id: number) => catalog.facilities.find(f => f.id === id)?.name ?? 'Facility #' + id
  function locationText(r: ParkingLocation) {
    const z = catalog.zones.find(x => x.id === r.zone_id)
    const s = catalog.slots.find(x => x.id === r.slot_id)
    return [labelFacility(r.facility_id), z?.name, z?.floor ? 'Level ' + z.floor : null, s?.slot_code ? 'Slot ' + s.slot_code : null]
      .filter(Boolean).join(' · ')
  }
  const formatTime = (s: string) => new Date(s).toLocaleString()
  async function update(action: () => Promise<unknown>, success: string) {
    setError(''); setMessage(''); setBusy(true)
    try {
      await action()
      setMessage(success)
      setRecordReload(n => n + 1)
      return true
    } catch (e) {
      setError(errorMessage(e))
      return false
    } finally { setBusy(false) }
  }
  async function submit(e: FormEvent) {
    e.preventDefault()
    const saved = await update(async () => {
      const date = new Date(started)
      if (!Number.isFinite(date.getTime())) throw new Error('Enter a valid start time.')
      await createLocation({ facility_id: Number(facility), zone_id: zone ? Number(zone) : null,
        slot_id: slot ? Number(slot) : null, nickname: nickname.trim() || null,
        notes: notes.trim() || null, started_at: date.toISOString() })
    }, 'Parking location saved.')
    if (saved) setNotes('')
  }
  const current = filterLocations(records.filter(r => r.status === 'active'), '', '', '', '')
  const history = filterLocations(records, filterFacility, search, from, to)

  return <div className="my-parking">
    <LocalCarFinder />
    <header className="parking-intro"><div className="eyebrow">Vehicle services</div>
      <h1>My Parking</h1><p>Save a parking location and find it again later.</p></header>
    {recordsLoading && <p role="status">Loading parking records...</p>}
    {recordError && <p role="alert" className="parking-warning">{recordError} <button onClick={() => setRecordReload(n => n + 1)}>Retry</button></p>}
    {error && <p role="alert" className="parking-warning">{error}</p>}
    {message && <p role="status" className="parking-success">{message}</p>}
    <section className="parking-panel"><h2>My Current Parking</h2>
      {!recordsLoading && !recordError && current.length === 0 ? <p>No active parking location recorded.</p> :
        current.map(r => <article className="parking-entry" key={r.id}>
          <strong>{r.nickname || 'Unnamed vehicle'}</strong><p>{locationText(r)}</p>
          <p>Started {formatTime(r.started_at)} · Manually recorded</p>
          {r.notes && <p>Notes: {r.notes}</p>}
          <button disabled={busy || recordsLoading || !!recordError} onClick={() => update(() => completeLocation(r.id), 'Parking session completed.')}>Complete session</button>
        </article>)}
    </section>
    <section className="parking-panel"><h2>Record Parking</h2>
      {loading && <p role="status">Loading facilities and parking locations…</p>}
      {catalogError && <p role="alert">{catalogError} <button onClick={() => setReload(n => n + 1)}>Retry</button></p>}
      {!loading && !catalogError && !catalog.facilities.length && <p>No facilities are registered yet.</p>}
      <form onSubmit={submit} className="parking-form">
        <label>Facility<select required value={facility} onChange={e => { setFacility(e.target.value); setZone(''); setSlot('') }}>
          <option value="">Select facility</option>{catalog.facilities.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select></label>
        <label>Zone / level (optional)<select value={zone} disabled={!facility} onChange={e => { setZone(e.target.value); setSlot('') }}>
          <option value="">Unknown</option>{catalog.zones.filter(z => String(z.facility_id) === facility).map(z =>
            <option key={z.id} value={z.id}>{z.name}{z.floor ? ' · Level ' + z.floor : ''}</option>)}
        </select></label>
        <label>Parking slot (optional)<select value={slot} disabled={!zone} onChange={e => setSlot(e.target.value)}>
          <option value="">Unknown</option>{catalog.slots.filter(s => String(s.zone_id) === zone).map(s =>
            <option key={s.id} value={s.id}>{s.slot_code}</option>)}
        </select></label>
        <label>Vehicle nickname (optional)<input maxLength={80} value={nickname} onChange={e => setNickname(e.target.value)} /></label>
        <label>Parking start time<input required type="datetime-local" value={started} onChange={e => setStarted(e.target.value)} /></label>
        <label>Notes (optional)<textarea maxLength={500} value={notes} onChange={e => setNotes(e.target.value)} /></label>
        <button type="submit" disabled={loading || !!catalogError || recordsLoading || !!recordError || busy || !catalog.facilities.length}>Save parking location</button>
      </form>
    </section>
    <section className="parking-panel"><h2>Parking History</h2>
      <div className="parking-form">
        <label>Facility filter<select value={filterFacility} onChange={e => setFilterFacility(e.target.value)}>
          <option value="">All facilities</option>{catalog.facilities.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select></label>
        <label>Search nickname<input value={search} onChange={e => setSearch(e.target.value)} /></label>
        <label>From date<input type="date" value={from} onChange={e => setFrom(e.target.value)} /></label>
        <label>To date<input type="date" value={to} onChange={e => setTo(e.target.value)} /></label>
      </div>
      {!recordsLoading && !recordError && !history.length && <p>No parking records match this view.</p>}
      {history.map(r => <article className="parking-entry" key={r.id}>
        <strong>{r.nickname || 'Unnamed vehicle'} · {r.ended_at ? 'Completed' : 'Active'}</strong>
        <p>{locationText(r)}</p><p>{formatTime(r.started_at)}</p>
        <details><summary>Session details</summary><p>Manually recorded</p>
          {r.ended_at && <p>Completed {formatTime(r.ended_at)}</p>}
          {r.notes && <p>Notes: {r.notes}</p>}
          <button disabled={busy || recordsLoading || !!recordError} onClick={() => {
            if (window.confirm('Delete this parking record?')) update(() => deleteLocation(r.id), 'Parking record deleted.')
          }}>Delete record</button>
        </details>
      </article>)}
    </section>
  </div>
}
