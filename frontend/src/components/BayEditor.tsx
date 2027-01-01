import { useEffect, useRef, useState } from 'react'
import { CarFront, Grid2x2Plus, Pencil, Play, Save, Square, Trash2, Undo2 } from 'lucide-react'
import { errorMessage } from '../services/cameraApi'
import { recordingApi, type Bay, type BayLayout, type Recording } from '../services/recordingApi'
import { splitRow, type Point } from '../services/bayGeometry'

type Mode = 'row' | 'single' | 'edit'
const help: Record<Mode, string> = {
  row: 'Click the four outer corners of a whole row, going around it. Start at the first bay and go along the row first.',
  single: 'Click the four corners of one bay.',
  edit: 'Click a bay to select it, then drag its corners, rename it or delete it.',
}

interface Props { recording: Recording; consent: boolean; busy: boolean; onSaved: (row: Recording, start: boolean) => void }

export function BayEditor({ recording, consent, busy, onSaved }: Props) {
  const [bays, setBays] = useState<Bay[]>([])
  const [history, setHistory] = useState<Bay[][]>([])
  const [mode, setMode] = useState<Mode>('row')
  const [points, setPoints] = useState<Point[]>([])
  const [count, setCount] = useState(5)
  const [prefix, setPrefix] = useState('A-')
  const [selected, setSelected] = useState<number | null>(null)
  const [layouts, setLayouts] = useState<BayLayout[]>([])
  const [layoutName, setLayoutName] = useState('')
  const [zoom, setZoom] = useState(1)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const svg = useRef<SVGSVGElement>(null)
  const drag = useRef<number | null>(null)
  const height = 1000 * recording.height / recording.width

  useEffect(() => {
    let alive = true
    recordingApi.bays(recording.id).then(b => { if (alive) { setBays(b); setMode(b.length ? 'edit' : 'row') } })
      .catch(e => { if (alive) setError(errorMessage(e)) })
    recordingApi.layouts(recording.facility_id).then(l => { if (alive) setLayouts(l) }).catch(() => undefined)
    return () => { alive = false }
  }, [recording.id, recording.facility_id])

  function change(next: Bay[]) { setHistory(old => [...old.slice(-30), bays]); setBays(next); setError(''); setMessage('') }
  function labels(number: number, start = prefix) {
    const used = new Set(bays.map(b => b.label)), result: string[] = []
    for (let n = 1; result.length < number; n++) {
      const label = start + String(n).padStart(2, '0')
      if (!used.has(label)) result.push(label)
    }
    return result
  }
  function position(e: React.PointerEvent | React.MouseEvent): Point {
    const box = svg.current!.getBoundingClientRect()
    const clamp = (v: number) => Math.min(1, Math.max(0, v))
    return [clamp((e.clientX - box.left) / box.width), clamp((e.clientY - box.top) / box.height)]
  }
  function click(e: React.MouseEvent) {
    if (mode === 'edit') { if (e.target === svg.current) setSelected(null); return }
    const next = [...points, position(e)]
    if (next.length < 4) { setPoints(next); return }
    if (mode === 'single') { change([...bays, { label: labels(1)[0], polygon: next }]); setPoints([]) }
    else setPoints(next.slice(0, 4))
  }
  function addRow() {
    const names = labels(count)
    change([...bays, ...splitRow(points, count).map((polygon, i) => ({ label: names[i], polygon }))]); setPoints([])
  }
  function move(e: React.PointerEvent) {
    if (drag.current === null || selected === null) return
    const at = position(e), corner = drag.current
    setBays(old => old.map((b, i) => i === selected ? { ...b, polygon: b.polygon.map((p, j) => j === corner ? at : p) } : b))
  }
  async function vehicles() {
    setWorking(true); setError('')
    try {
      const found = await recordingApi.findVehicles(recording.id)
      const names = labels(found.length, 'V-')
      change([...bays, ...found.map(({ box: [a, b, c, d] }, i): Bay => ({ label: names[i], polygon: [[a, b], [c, b], [c, d], [a, d]] }))])
      setMode('edit')
      setMessage(`${found.length} vehicles found. Only occupied places can be found this way, so add the empty bays yourself and remove vehicles that are driving.`)
    } catch (e) { setError(errorMessage(e)) } finally { setWorking(false) }
  }
  async function save(start: boolean) {
    setWorking(true); setError('')
    try { onSaved(await recordingApi.saveBays(recording.id, bays), start) }
    catch (e) { setError(errorMessage(e)) } finally { setWorking(false) }
  }
  async function saveLayout() {
    setWorking(true); setError('')
    try {
      const row = await recordingApi.saveLayout({ facility_id: recording.facility_id, camera_id: recording.camera_id, name: layoutName.trim(), bays })
      setLayouts(old => [...old.filter(l => l.id !== row.id), row]); setLayoutName('')
      setMessage(recording.camera_id ? 'Layout saved. New uploads from this camera will use it automatically.' : 'Layout saved. Load it for other files from the same viewpoint.')
    } catch (e) { setError(errorMessage(e)) } finally { setWorking(false) }
  }
  const draw = (polygon: Point[]) => polygon.map(([x, y]) => `${x * 1000},${y * height}`).join(' ')
  const preview = mode === 'row' && points.length === 4 ? splitRow(points, count) : []
  const current = selected === null ? undefined : bays[selected]
  const duplicate = new Set(bays.map(b => b.label.trim())).size !== bays.length || bays.some(b => !b.label.trim())
  const locked = busy || working

  return <section className="bay-editor" aria-label="Mark parking bays">
    <div className="heading-row"><h3>Mark the parking bays ({bays.length})</h3>
      <div className="button-row">
        <button className="secondary-button" disabled={locked} onClick={() => void vehicles()}><CarFront size={15} /> Find vehicles</button>
        {layouts.length > 0 && <select aria-label="Load a saved layout" value="" onChange={e => {
          const layout = layouts.find(l => String(l.id) === e.target.value)
          if (layout) { change(layout.bays); setMode('edit'); setSelected(null); setPoints([]) }
        }}><option value="">Load saved layout…</option>{layouts.map(l => <option key={l.id} value={l.id}>{l.name} ({l.bays.length})</option>)}</select>}
      </div></div>
    <div className="toolbar">
      <div className="chips" role="group" aria-label="Marking tool">
        {([['row', 'Row of bays', Grid2x2Plus], ['single', 'One bay', Square], ['edit', 'Edit', Pencil]] as const).map(([m, text, Icon]) =>
          <button key={m} className={'chip' + (mode === m ? ' on' : '')} aria-pressed={mode === m} onClick={() => { setMode(m); setPoints([]); setSelected(null) }}><Icon size={13} /> {text}</button>)}
      </div>
      {mode !== 'edit' && <label className="narrow">Label starts with<input value={prefix} maxLength={12} onChange={e => setPrefix(e.target.value)} /></label>}
      {mode === 'row' && <label className="narrow">Bays in row<input type="number" min="1" max="60" value={count}
        onChange={e => setCount(Math.min(60, Math.max(1, Math.floor(Number(e.target.value)) || 1)))} /></label>}
      {mode === 'row' && points.length === 4 && <button className="primary-button" onClick={addRow}>Add {count} bays</button>}
      {current && <><label className="narrow">Bay label<input value={current.label} maxLength={36}
        onChange={e => setBays(bays.map((b, i) => i === selected ? { ...b, label: e.target.value } : b))} /></label>
        <button className="secondary-button" onClick={() => { change(bays.filter((_, i) => i !== selected)); setSelected(null) }}><Trash2 size={15} /> Delete bay</button></>}
      <button className="secondary-button" disabled={!points.length && !history.length} onClick={() => {
        if (points.length) setPoints(points.slice(0, -1))
        else { setBays(history[history.length - 1]); setHistory(history.slice(0, -1)); setSelected(null) }
      }}><Undo2 size={15} /> Undo</button>
      <label className="narrow">Zoom<select value={zoom} onChange={e => setZoom(Number(e.target.value))}>
        {[1, 1.5, 2, 3].map(z => <option key={z} value={z}>{z * 100}%</option>)}</select></label>
    </div>
    <p className="help-text">{help[mode]}</p>
    <div className="bay-stage"><div style={{ width: `${zoom * 100}%`, position: 'relative' }}>
      <img src={recordingApi.poster(recording.id)} alt="First picture of the file" draggable={false} />
      <svg ref={svg} viewBox={`0 0 1000 ${height}`} preserveAspectRatio="none" className={mode === 'edit' ? '' : 'drawing'}
        onClick={click} onPointerMove={move} onPointerUp={() => { drag.current = null }} onPointerLeave={() => { drag.current = null }}>
        {bays.map((b, i) => <g key={i} onClick={() => { if (mode === 'edit') setSelected(i) }}>
          <polygon points={draw(b.polygon)} className={'bay-outline' + (selected === i ? ' selected' : '')} />
          <text x={b.polygon.reduce((s, p) => s + p[0], 0) / b.polygon.length * 1000} y={b.polygon.reduce((s, p) => s + p[1], 0) / b.polygon.length * height}
            textAnchor="middle" dominantBaseline="middle" fontSize={15 / zoom}>{b.label}</text></g>)}
        {preview.map((p, i) => <polygon key={'p' + i} points={draw(p)} className="bay-outline draft" />)}
        {points.length > 1 && !preview.length && <polyline points={draw(points)} className="bay-outline draft" />}
        {points.map(([x, y], i) => <circle key={i} cx={x * 1000} cy={y * height} r={6 / zoom} className="corner" />)}
        {current?.polygon.map(([x, y], j) => <circle key={'c' + j} cx={x * 1000} cy={y * height} r={8 / zoom} className="corner grab"
          onPointerDown={e => { e.stopPropagation(); setHistory(old => [...old.slice(-30), bays]); drag.current = j }} onClick={e => e.stopPropagation()} />)}
      </svg></div></div>
    {error && <div className="notice error" role="alert">{error}</div>}
    {message && <div className="notice success" role="status">{message}</div>}
    {duplicate && <div className="notice error" role="alert">Every bay needs its own label.</div>}
    {!consent && <p className="help-text">Tick the permission box above to start the analysis.</p>}
    <div className="toolbar">
      <button className="primary-button" disabled={locked || !bays.length || duplicate || !consent} onClick={() => void save(true)}><Play size={15} /> Save and analyse</button>
      <button className="secondary-button" disabled={locked || duplicate} onClick={() => void save(false)}>Save only</button>
      <label>Reuse for this viewpoint<input placeholder="Layout name, e.g. Gate camera" maxLength={120} value={layoutName} onChange={e => setLayoutName(e.target.value)} /></label>
      <button className="secondary-button" disabled={locked || !layoutName.trim() || !bays.length || duplicate} onClick={() => void saveLayout()}><Save size={15} /> Save layout</button>
    </div>
  </section>
}
