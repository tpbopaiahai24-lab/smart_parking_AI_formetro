import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { FileSpreadsheet } from 'lucide-react'
import { apiUrl } from '../services/api'
import { localZone } from '../services/analyticsApi'
import { cameraApi, errorMessage } from '../services/cameraApi'
import type { Facility } from '../types/camera'

interface Preview {
  format: string; columns: string[]; mapping: Record<string, string>; rows: number; problem: string | null; shape: string | null
  sample: (string | null)[][]; snapshots: number; skipped: Record<string, number>; notes: string[]
  start: string | null; end: string | null; average_percentage: number | null; saved: boolean
}
const roles = [['time', 'Date and time'], ['occupied', 'Occupied count'], ['available', 'Free count'], ['percent', 'Occupancy %'],
  ['total', 'Total bays'], ['bay', 'Bay name'], ['status', 'Bay status'], ['entry', 'Entry time'], ['exit', 'Exit time']]
const shapes: Record<string, string> = { totals: 'Totals over time', bays: 'Readings for each bay', visits: 'Entry and exit times' }

export function DataImportPage() {
  const [facilities, setFacilities] = useState<Facility[]>([])
  const [facility, setFacility] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [mapping, setMapping] = useState<Record<string, string> | null>(null)
  const [capacity, setCapacity] = useState('')
  const [zone, setZone] = useState(localZone)
  const [order, setOrder] = useState('')
  const [preview, setPreview] = useState<Preview | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [dragging, setDragging] = useState(false)
  useEffect(() => {
    const c = new AbortController()
    cameraApi.facilities(c.signal).then(f => { setFacilities(f); setFacility(f[0] ? String(f[0].id) : '') })
      .catch(e => { if (!c.signal.aborted) setError(errorMessage(e)) })
    return () => c.abort()
  }, [])
  async function send(save: boolean, columns = mapping, source = file) {
    if (!source || !facility) return
    setBusy(true); setError('')
    const query = new URLSearchParams({ facility_id: facility, save: String(save), timezone: zone })
    if (capacity) query.set('capacity', capacity)
    if (order) query.set('day_first', String(order === 'day'))
    if (columns) query.set('mapping', JSON.stringify(columns))
    try {
      const response = await fetch(apiUrl('/api/v1/data-import?' + query), { method: 'POST', body: source, headers: { 'Content-Type': 'application/octet-stream' } })
      const body = await response.json() as Preview & { detail?: unknown }
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'The file could not be imported. Check the settings.')
      setPreview(body); setMapping(body.mapping)
    } catch (e) { setError(errorMessage(e)); if (!save) setPreview(null) } finally { setBusy(false) }
  }
  function choose(next: File | undefined) {
    if (!next) return
    setFile(next); setMapping(null); setPreview(null)
    void send(false, null, next)
  }
  function assign(role: string, column: string) {
    const next = { ...mapping }
    if (column) next[role] = column
    else delete next[role]
    setMapping(next); void send(false, next)
  }
  const day = (s: string | null) => s ? new Date(s).toLocaleString() : '—'
  return <>
    <div className="page-heading"><div className="eyebrow section-eyebrow">DATA</div><h1>Import occupancy data</h1>
      <p>Load past occupancy from Excel, CSV, TSV or JSON. Columns are recognised for you, and nothing is saved until you confirm.</p></div>
    {error && <div className="notice error" role="alert">{error}</div>}
    <section className="panel register-panel">
      <label className={'dropzone' + (dragging ? ' over' : '')} onDragOver={e => { e.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)}
        onDrop={e => { e.preventDefault(); setDragging(false); if (!busy && facility) choose(e.dataTransfer.files[0]) }}>
        <FileSpreadsheet size={26} /><strong>{file?.name ?? 'Drop a data file here or click to choose'}</strong>
        <span>Totals over time, readings per bay, or entry and exit times</span>
        <input type="file" aria-label="Data file" accept=".csv,.tsv,.txt,.xlsx,.xlsm,.json,.jsonl,.geojson" disabled={busy || !facility} onChange={e => choose(e.target.files?.[0])} /></label>
      <div className="toolbar">
        <label>Facility<select value={facility} onChange={e => setFacility(e.target.value)}>{facilities.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}</select></label>
        <label>Total bays (if not in the file)<input type="number" min="1" max="100000" value={capacity} onChange={e => setCapacity(e.target.value)} /></label>
        <label>Time zone of the file<input value={zone} onChange={e => setZone(e.target.value)} /></label>
        <label>Date order<select value={order} onChange={e => setOrder(e.target.value)}><option value="">Detect</option><option value="day">Day/month</option><option value="month">Month/day</option></select></label>
        <button className="secondary-button" disabled={busy || !file} onClick={() => void send(false)}>{busy ? 'Reading…' : 'Check again'}</button>
      </div>
      {!facilities.length && !error && <p className="help-text">Register a facility under CCTV Cameras first.</p>}
    </section>
    {preview && <section className="panel register-panel">
      <div className="panel-heading"><div><h2>{preview.saved ? 'Imported' : 'Check before importing'}</h2>
        <p>{preview.format} · {preview.rows.toLocaleString()} rows{preview.shape ? ` · ${shapes[preview.shape]}` : ''}</p></div></div>
      {preview.problem ? <div className="notice error" role="alert">{preview.problem}</div> : <div className="analytics-kpis">
        {[['Moments', preview.snapshots.toLocaleString()], ['Average occupancy', preview.average_percentage === null ? '—' : preview.average_percentage.toFixed(1) + '%'],
          ['From', day(preview.start)], ['To', day(preview.end)]].map(([k, v]) => <div className="panel" key={k}><span>{k}</span><strong className="small">{v}</strong></div>)}</div>}
      {Object.entries(preview.skipped).map(([why, n]) => <p className="notice neutral" key={why}>{n.toLocaleString()} rows: {why}</p>)}
      {preview.notes.map(n => <p className="help-text" key={n}>{n}</p>)}
      {preview.saved ? <div className="notice success" role="status">Saved. <Link className="panel-link" to="/analytics">Open Analytics</Link> and set the dates to this period.</div> : <>
        <h3>Columns</h3>
        <div className="toolbar">{roles.map(([role, text]) => <label key={role}>{text}<select disabled={busy} value={mapping?.[role] ?? ''} onChange={e => assign(role, e.target.value)}>
          <option value="">Not in file</option>{preview.columns.map(c => <option key={c} value={c}>{c}</option>)}</select></label>)}</div>
        <div className="table-wrap"><table><thead><tr>{preview.columns.map(c => <th key={c}>{c}</th>)}</tr></thead>
          <tbody>{preview.sample.map((r, i) => <tr key={i}>{preview.columns.map((c, j) => <td key={c}>{r[j] ?? ''}</td>)}</tr>)}</tbody></table></div>
        <button className="primary-button" disabled={busy || !!preview.problem} onClick={() => void send(true)}>Import {preview.snapshots.toLocaleString()} moments</button>
        <p className="help-text">Importing the same period again replaces it.</p></>}
    </section>}
  </>
}
