import { useCallback, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Bike, Bus, CarFront, Search } from 'lucide-react'
import { ApiNotice } from '../components/ApiNotice'
import { useToasts } from '../components/toast'
import { usePolling } from '../hooks/usePolling'
import { errorMessage } from '../services/cameraApi'
import { loadLayout, parkingApi, type SlotStatus } from '../services/parkingApi'
import type { ParkingSlot } from '../types/camera'

const nextStatus: Record<SlotStatus, SlotStatus> = { unknown: 'available', available: 'occupied', occupied: 'unknown' }
const label: Record<SlotStatus, string> = { available: 'Free', occupied: 'Occupied', unknown: 'Unknown' }
const icons: Record<string, typeof CarFront> = { motorcycle: Bike, bus: Bus }

export function ParkingMapPage() {
  const load = useCallback((signal: AbortSignal) => loadLayout(signal), [])
  const layout = usePolling(load, 8000)
  const [params, setParams] = useSearchParams()
  const [filter, setFilter] = useState<SlotStatus | 'all'>('all')
  const [query, setQuery] = useState('')
  const [highlight, setHighlight] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [toast, toasts] = useToasts()
  const facilities = layout.data?.facilities ?? []
  const facility = facilities.find(f => String(f.id) === params.get('facility')) ?? facilities[0]
  const zones = (layout.data?.zones ?? []).filter(z => z.facility_id === facility?.id)
  const slots = (layout.data?.slots ?? []).filter(s => zones.some(z => z.id === s.zone_id))
  const visible = (s: ParkingSlot) => (filter === 'all' || s.status === filter) &&
    s.slot_code.toLowerCase().includes(query.trim().toLowerCase())

  async function cycle(slot: ParkingSlot) {
    setBusy(true)
    try {
      const status = nextStatus[slot.status]
      await parkingApi.setStatus(slot.id, status)
      toast(`${slot.slot_code} marked ${label[status].toLowerCase()}.`)
      layout.refresh()
    } catch (e) { toast(errorMessage(e), true) } finally { setBusy(false) }
  }
  function findFree() {
    const free = slots.find(s => s.status === 'available')
    if (!free) { toast('No bay is marked free here.', true); return }
    setFilter('all'); setQuery(''); setHighlight(free.id)
    setTimeout(() => document.getElementById('bay-' + free.id)?.scrollIntoView?.({ behavior: 'smooth', block: 'center' }), 0)
  }
  async function addBays(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const value = (name: string) => String(new FormData(form).get(name)).trim()
    const floor = value('floor'), name = value('zone'), prefix = value('prefix'), count = Number(value('count'))
    if (!facility || !floor || !name) return
    setBusy(true)
    let made = 0
    try {
      const zone = zones.find(z => z.floor === floor && z.name === name) ??
        await parkingApi.createZone(facility.id, name, floor)
      const taken = new Set(slots.filter(s => s.zone_id === zone.id).map(s => s.slot_code))
      for (let n = 1; made < count; n++) {
        const code = prefix + String(n).padStart(2, '0')
        if (taken.has(code)) continue
        await parkingApi.createSlot(zone.id, code, value('type'))
        made++
      }
      toast(`${made} bays added.`)
      form.reset()
    } catch (e) { toast(`${errorMessage(e)} (${made} of ${count} bays added)`, true) }
    finally { setBusy(false); layout.refresh() }
  }

  return <>
    <div className="page-heading"><div className="eyebrow section-eyebrow">BAY OPERATIONS</div>
      <h1>Parking map</h1><p>Click a bay to change it: unknown → free → occupied. These are operator records, not camera detections.</p></div>
    <ApiNotice loading={layout.loading} error={layout.error} retry={layout.refresh} />
    {layout.data && !facility && <section className="panel workspace-empty"><h2>No facilities registered</h2>
      <p>Register a facility under CCTV Cameras first.</p></section>}
    {facility && <>
      <section className="panel register-panel">
        <div className="toolbar">
          <label>Facility<select value={facility.id} onChange={e => { setParams({ facility: e.target.value }); setHighlight(null) }}>
            {facilities.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}</select></label>
          <label>Find a bay<input type="search" placeholder="Bay code" value={query} onChange={e => setQuery(e.target.value)} /></label>
          <button className="primary-button" onClick={findFree}><Search size={16} /> Find a free bay</button>
        </div>
        <div className="chips" role="group" aria-label="Filter by status">
          {(['all', 'available', 'occupied', 'unknown'] as const).map(s => <button key={s} className={'chip' + (filter === s ? ' on' : '')}
            aria-pressed={filter === s} onClick={() => setFilter(s)}>
            {s === 'all' ? 'All' : label[s]} ({s === 'all' ? slots.length : slots.filter(x => x.status === s).length})</button>)}
        </div>
      </section>
      {zones.map(z => {
        const bays = slots.filter(s => s.zone_id === z.id && visible(s))
          .sort((a, b) => a.slot_code.localeCompare(b.slot_code, undefined, { numeric: true }))
        return <section className="panel register-panel" key={z.id}>
          <h2>Floor {z.floor} · {z.name}</h2>
          {!bays.length ? <p className="help-text">No bays match.</p> : <div className="bay-grid">{bays.map(s => {
            const Icon = icons[s.vehicle_type] ?? CarFront
            return <button key={s.id} id={'bay-' + s.id} disabled={busy} onClick={() => void cycle(s)}
              className={`bay ${s.status}${highlight === s.id ? ' highlight' : ''}`}
              aria-label={`Bay ${s.slot_code}, ${label[s.status]}. Change status`}>
              <Icon size={20} /><b>{s.slot_code}</b><span>{label[s.status]}</span></button>
          })}</div>}
        </section>
      })}
      <section className="panel register-panel">
        <h2>Add bays</h2>
        <form className="toolbar" onSubmit={addBays} style={{ marginTop: 14 }}>
          <label>Floor<input name="floor" required maxLength={40} placeholder="G" /></label>
          <label>Zone name<input name="zone" required maxLength={120} placeholder="North" /></label>
          <label>Code prefix<input name="prefix" required maxLength={10} placeholder="A-" /></label>
          <label>How many<input name="count" type="number" min="1" max="100" defaultValue="10" required /></label>
          <label>Vehicle type<select name="type"><option value="car">Car</option><option value="motorcycle">Motorcycle</option><option value="bus">Bus</option></select></label>
          <button className="primary-button" disabled={busy}>Add bays</button>
        </form>
      </section>
    </>}
    {toasts}
  </>
}
