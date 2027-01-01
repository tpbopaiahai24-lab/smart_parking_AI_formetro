import { useCallback, useEffect, useState } from 'react'
import { Download, LogIn, LogOut, Printer } from 'lucide-react'
import { ApiNotice } from '../components/ApiNotice'
import { useToasts } from '../components/toast'
import { usePolling } from '../hooks/usePolling'
import { errorMessage } from '../services/cameraApi'
import { csv, defaultRates, duration, estimateFee, minutesBetween, type Rates } from '../services/fees'
import { loadLayout, parkingApi, type GateSession } from '../services/parkingApi'

const money = (n: number) => '₹' + n.toLocaleString('en-IN')
function savedRates(): Rates {
  try { return { ...defaultRates, ...JSON.parse(localStorage.getItem('smartpark-rates') ?? '{}') as Partial<Rates> } }
  catch { return defaultRates }
}

interface Receipt { plate: string; bay: string; entry: string; exit: string; minutes: number; fee: number }

export function GatePage() {
  const load = useCallback(async (signal: AbortSignal) => {
    const [layout, vehicles, sessions] = await Promise.all([
      loadLayout(signal), parkingApi.vehicles(signal), parkingApi.sessions(signal)])
    return { ...layout, vehicles, sessions }
  }, [])
  const state = usePolling(load, 10000)
  const data = state.data
  const [plate, setPlate] = useState('')
  const [type, setType] = useState('car')
  const [slot, setSlot] = useState('')
  const [search, setSearch] = useState('')
  const [rates, setRates] = useState(savedRates)
  const [receipt, setReceipt] = useState<Receipt | null>(null)
  const [busy, setBusy] = useState(false)
  const [now, setNow] = useState(Date.now)
  const [toast, toasts] = useToasts()
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 15000); return () => clearInterval(timer) }, [])

  const vehicle = (s: GateSession) => data?.vehicles.find(v => v.id === s.vehicle_id)
  const bayName = (id: number | null) => {
    const bay = data?.slots.find(x => x.id === id)
    if (!bay) return '—'
    const zone = data?.zones.find(z => z.id === bay.zone_id)
    return `${bay.slot_code} (${data?.facilities.find(f => f.id === zone?.facility_id)?.name ?? 'Unknown facility'})`
  }
  const active = data?.sessions.filter(s => s.session_status === 'active') ?? []
  const closed = data?.sessions.filter(s => s.session_status === 'closed').reverse() ?? []
  const taken = new Set(active.map(s => s.slot_id))
  const freeBays = data?.slots.filter(s => s.status === 'available' && !taken.has(s.id) && s.vehicle_type === type) ?? []
  const shown = active.filter(s => (vehicle(s)?.registration_number ?? '').includes(search.trim().toUpperCase()))
  const fee = (s: GateSession, end: number) =>
    estimateFee(minutesBetween(s.entry_time, end), vehicle(s)?.vehicle_type ?? 'car', rates)

  async function checkIn(event: React.FormEvent) {
    event.preventDefault()
    const number = plate.replace(/[\s-]/g, '').toUpperCase()
    if (!data || !number) return
    setBusy(true)
    try {
      const known = data.vehicles.find(v => v.registration_number === number)
      if (known && active.some(s => s.vehicle_id === known.id)) { toast(`${number} is already checked in.`, true); return }
      const row = known ?? await parkingApi.createVehicle(number, type)
      const bay = freeBays.some(b => String(b.id) === slot) ? Number(slot) : null
      await parkingApi.checkIn(row.id, bay)
      setPlate(''); setSlot('')
      toast(`${number} checked in.`)
      if (bay) await parkingApi.setStatus(bay, 'occupied')
    } catch (e) { toast(errorMessage(e), true) }
    finally { setBusy(false); state.refresh() }
  }
  async function checkOut(session: GateSession) {
    const number = vehicle(session)?.registration_number ?? 'Vehicle'
    if (!window.confirm(`Check out ${number}?`)) return
    setBusy(true)
    try {
      const done = await parkingApi.checkOut(session.id)
      const end = Date.parse(done.exit_time!)
      setReceipt({ plate: number, bay: bayName(session.slot_id), entry: session.entry_time, exit: done.exit_time!,
        minutes: minutesBetween(session.entry_time, end), fee: fee(session, end) })
      toast(`${number} checked out.`)
      if (session.slot_id) await parkingApi.setStatus(session.slot_id, 'available')
    } catch (e) { toast(errorMessage(e), true) }
    finally { setBusy(false); state.refresh() }
  }
  function changeRate(key: keyof Rates, value: string) {
    const next = { ...rates, [key]: Math.max(0, Number(value) || 0) }
    setRates(next)
    try { localStorage.setItem('smartpark-rates', JSON.stringify(next)) } catch { /* Not saved. */ }
  }
  function download() {
    const rows = closed.map(s => [vehicle(s)?.registration_number ?? '', bayName(s.slot_id), s.entry_time, s.exit_time ?? '',
      Math.floor(minutesBetween(s.entry_time, Date.parse(s.exit_time!))), fee(s, Date.parse(s.exit_time!))])
    const url = URL.createObjectURL(new Blob([csv([['Plate', 'Bay', 'Entry (UTC)', 'Exit (UTC)', 'Minutes', 'Estimated fee at current rates (INR)'], ...rows])], { type: 'text/csv' }))
    const link = document.createElement('a')
    link.href = url; link.download = 'parking-history.csv'; link.click()
    URL.revokeObjectURL(url)
  }

  return <>
    <div className="page-heading"><div className="eyebrow section-eyebrow">GATE OPERATIONS</div>
      <h1>Entry &amp; exit</h1><p>Check vehicles in and out. Fees are estimates for the attendant; no payment is taken or stored.</p></div>
    <ApiNotice loading={state.loading} error={state.error} retry={state.refresh} />
    {receipt && <section className="panel receipt" aria-label="Exit slip">
      <h2>Exit slip · <span className="plate">{receipt.plate}</span></h2>
      <p>Bay {receipt.bay} · In {new Date(receipt.entry).toLocaleString()} · Out {new Date(receipt.exit).toLocaleString()}</p>
      <p>Duration {duration(receipt.minutes)} · <strong>Estimated fee {money(receipt.fee)}</strong></p>
      <div className="button-row"><button className="primary-button" onClick={() => window.print()}><Printer size={15} /> Print</button>
        <button className="secondary-button" onClick={() => setReceipt(null)}>Close</button></div>
    </section>}
    <div className="split">
      <div>
        <section className="panel register-panel"><h2>Check in</h2>
          <form className="stack" onSubmit={checkIn}>
            <label>Number plate<input required maxLength={40} placeholder="KA01AB1234" value={plate} onChange={e => setPlate(e.target.value.toUpperCase())} /></label>
            <label>Vehicle type<select value={type} onChange={e => { setType(e.target.value); setSlot('') }}>
              <option value="car">Car</option><option value="motorcycle">Motorcycle</option><option value="bus">Bus</option></select></label>
            <label>Bay<select value={slot} onChange={e => setSlot(e.target.value)}><option value="">No bay assigned</option>
              {freeBays.map(b => <option key={b.id} value={b.id}>{bayName(b.id)}</option>)}</select></label>
            <button className="primary-button" disabled={busy || !data || !!state.error}><LogIn size={16} /> Check in</button>
          </form>
        </section>
        <section className="panel register-panel"><h2>Hourly rates (₹)</h2>
          <div className="stack">{([['car', 'Car per hour'], ['motorcycle', 'Motorcycle per hour'], ['other', 'Bus or other per hour'], ['freeMinutes', 'Free minutes']] as const)
            .map(([key, text]) => <label key={key}>{text}<input type="number" min="0" value={rates[key]} onChange={e => changeRate(key, e.target.value)} /></label>)}
            <p className="help-text">Saved in this browser only.</p></div>
        </section>
      </div>
      <div>
        <section className="panel register-panel">
          <h2>Parked now ({active.length})</h2>
          <div className="toolbar" style={{ marginTop: 12 }}><label>Search plate<input type="search" value={search} onChange={e => setSearch(e.target.value)} /></label></div>
          {!shown.length && <p className="help-text">No matching vehicles are checked in.</p>}
          <div className="recording-list">{shown.map(s => <div className="recording-row" key={s.id}>
            <div><span className="plate">{vehicle(s)?.registration_number}</span>
              <p className="help-text">Bay {bayName(s.slot_id)} · {duration(minutesBetween(s.entry_time, now))} · about {money(fee(s, now))}</p></div>
            <button className="secondary-button" disabled={busy} onClick={() => void checkOut(s)}><LogOut size={15} /> Check out</button>
          </div>)}</div>
        </section>
        <section className="panel register-panel">
          <div className="heading-row"><h2>History</h2>
            <button className="secondary-button" disabled={!closed.length} onClick={download}><Download size={15} /> Export CSV</button></div>
          {!closed.length && <p className="help-text">No completed visits yet.</p>}
          <div className="recording-list">{closed.slice(0, 8).map(s => <div className="recording-row" key={s.id}>
            <span className="plate">{vehicle(s)?.registration_number}</span>
            <span className="help-text">{duration(minutesBetween(s.entry_time, Date.parse(s.exit_time!)))} · left {new Date(s.exit_time!).toLocaleString()}</span>
          </div>)}</div>
        </section>
      </div>
    </div>
    {toasts}
  </>
}
