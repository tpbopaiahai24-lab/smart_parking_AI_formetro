import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Download, Film, Grid3x3, Upload } from 'lucide-react'
import { cameraApi, errorMessage } from '../services/cameraApi'
import { recordingApi, type Frame, type Recording } from '../services/recordingApi'
import type { Camera, Facility } from '../types/camera'
import { BayEditor } from '../components/BayEditor'
import { RecordingTimeline } from '../components/RecordingTimeline'
import { RecordingDiagnostics } from '../components/RecordingDiagnostics'

const ACCEPT = 'image/*,video/*,.heic,.heif,.avif,.tif,.tiff,.bmp,.mkv,.avi,.wmv,.flv,.ts,.mts,.m2ts,.mpg,.mpeg,.3gp,.ogv'
const isData = (f: File) => /\.(csv|tsv|xlsx|xls|json|jsonl|txt)$/i.test(f.name)
const playable = (r: Recording) => r.media_kind !== 'photo' && /\.(mp4|m4v|mov|webm|ogv)$/i.test(r.filename)
const active = (r: Recording) => r.status === 'queued' || r.status === 'running'

export function RecordingsPage() {
  const [facilities, setFacilities] = useState<Facility[]>([])
  const [facility, setFacility] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [dragging, setDragging] = useState(false)
  const [notice, setNotice] = useState('')
  const [editing, setEditing] = useState(false)
  const [captureTime, setCaptureTime] = useState('')
  const [editCapture, setEditCapture] = useState('')
  const [cameras, setCameras] = useState<Camera[]>([])
  const [cameraId, setCameraId] = useState('')
  const [editCamera, setEditCamera] = useState('')
  const [progress, setProgress] = useState<number | null>(null)
  const [rows, setRows] = useState<Recording[]>([])
  const [selected, setSelected] = useState('')
  const [frames, setFrames] = useState<Frame[]>([])
  const [frameIndex, setFrameIndex] = useState(0)
  const [frameOffset, setFrameOffset] = useState(0)
  const [frameTotal, setFrameTotal] = useState(0)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [privacyConsent, setPrivacyConsent] = useState(false)
  const [addingFacility, setAddingFacility] = useState(false)
  const [facilityName, setFacilityName] = useState('')
  const [facilityAddress, setFacilityAddress] = useState('')
  const current = rows.find(r => r.id === selected)
  const results = useRef<HTMLElement>(null)
  const shown = current?.id
  useEffect(() => { if (shown) results.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' }) }, [shown])

  useEffect(() => {
    let alive = true
    cameraApi.facilities().then(f => { if (alive) setFacilities(f) }).catch(e => { if (alive) setError(errorMessage(e)) })
    cameraApi.list().then(c => { if (alive) setCameras(c) }).catch(e => { if (alive) setError(errorMessage(e)) })
    return () => { alive = false }
  }, [])
  useEffect(() => {
    let alive = true
    const refresh = () => recordingApi.list().then(items => { if (alive) setRows(items) })
      .catch(e => { if (alive) setError(errorMessage(e)) })
    void refresh()
    const timer = window.setInterval(refresh, 2500)
    return () => { alive = false; window.clearInterval(timer) }
  }, [])
  useEffect(() => {
    let alive = true
    if (!selected) { setFrames([]); return }
    const refresh = () => recordingApi.frames(selected, frameOffset).then(p => {
      if (alive) { setFrames(p.items); setFrameTotal(p.total) }
    }).catch(e => { if (alive) setError(errorMessage(e)) })
    void refresh()
    const timer = window.setInterval(refresh, 2500)
    return () => { alive = false; window.clearInterval(timer) }
  }, [selected, frameOffset])
  function choose(id: string) {
    setSelected(id); setEditing(false); setNotice(''); setFrameIndex(0); setFrameOffset(0); setFrames([]); setFrameTotal(0)
    setEditCapture(''); setEditCamera('')
  }
  function pick(list: FileList | null) {
    const chosen = Array.from(list ?? [])
    setError(chosen.some(isData) ? 'Spreadsheets and data files belong on the Data Import page.' : '')
    setFiles(chosen.filter(f => !isData(f)))
  }
  async function upload() {
    if (!files.length || !facility) return
    setBusy(true); setError('')
    const left = [...files], failed: string[] = []
    for (const file of files) {
      setProgress(0)
      try {
        const row = await recordingApi.upload(file, Number(facility), setProgress,
          captureTime ? new Date(captureTime).toISOString() : undefined, cameraId ? Number(cameraId) : undefined, privacyConsent)
        setRows(old => [row, ...old.filter(r => r.id !== row.id)]); choose(row.id)
        left.splice(left.indexOf(file), 1)
      } catch (e) { failed.push(`${file.name}: ${errorMessage(e)}`) }
    }
    setFiles(left); setBusy(false); setProgress(null)
    if (failed.length) setError(failed.join(' '))
    else setCaptureTime('')
  }
  async function start(id: string) {
    setBusy(true); setError('')
    try {
      const row = await recordingApi.start(id, privacyConsent)
      setRows(old => old.map(r => r.id === id ? row : r)); choose(id)
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  function saved(row: Recording, analyse: boolean) {
    setRows(old => old.map(r => r.id === row.id ? row : r)); choose(row.id)
    if (analyse) void start(row.id)
    else setNotice('Bays saved.')
  }
  async function toMap(id: string) {
    setBusy(true); setError(''); setNotice('')
    try {
      const r = await recordingApi.applyToMap(id)
      setNotice(`${r.updated} bays updated on the parking map.` + (r.uncertain ? ` ${r.uncertain} uncertain bays were left unchanged.` : '') +
        (r.unmatched.length ? ` No single map bay has the same code as: ${r.unmatched.slice(0, 8).join(', ')}${r.unmatched.length > 8 ? '…' : ''}.` : ''))
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  async function remove(id: string) {
    if (!window.confirm('Delete this recording and its results?')) return
    setBusy(true); setError('')
    try {
      await recordingApi.remove(id)
      setRows(old => old.filter(r => r.id !== id))
      if (selected === id) choose('')
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  async function createFacility(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true); setError('')
    try {
      const row = await cameraApi.createFacility(facilityName.trim(), facilityAddress.trim())
      setFacilities(old => [...old, row]); setFacility(String(row.id))
      setCameraId('')
      setAddingFacility(false); setFacilityName(''); setFacilityAddress('')
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  async function saveCapture(id: string) {
    if (!editCapture) return
    setBusy(true); setError('')
    try {
      const row = await recordingApi.captureTime(id, new Date(editCapture).toISOString(),
        editCamera ? Number(editCamera) : undefined)
      setRows(old => old.map(r => r.id === id ? row : r)); setEditCapture(''); setEditCamera('')
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  const frame = frames[frameIndex]
  const frameSpaces = frame?.spaces ?? []
  const frameSummary = frame ? {
    total: frameSpaces.length,
    available: frameSpaces.filter(space => space.status === 'available').length,
    occupied: frameSpaces.filter(space => space.status === 'occupied').length,
    uncertain: frameSpaces.filter(space => space.status === 'uncertain').length,
    percentage: frameSpaces.length
      ? 100 * frameSpaces.filter(space => space.status === 'occupied').length / frameSpaces.length
      : null,
  } : null
  return <>
    <div className="page-heading"><div className="eyebrow section-eyebrow">VIDEO OPERATIONS</div>
      <h1>Photo and video analysis</h1><p>Upload a picture or recording, mark the bays once, and see which are free.</p></div>
    {error && <div className="notice error" role="alert">{error} <button className="text-button" onClick={() => setError('')}>Dismiss</button>
      {error.includes('Data Import') && <Link className="panel-link" to="/data-import">Open Data Import</Link>}</div>}
    {notice && <div className="notice success" role="status">{notice}</div>}
    <section className="panel register-panel">
      <div className="panel-heading"><div className="panel-icon"><Upload size={21} /></div>
        <div><h2>Upload photos or videos</h2><p>JPG, PNG, HEIC, WebP, TIFF, MP4, MOV, AVI, MKV, WebM and most other formats</p></div></div>
      <label className={'dropzone' + (dragging ? ' over' : '')} onDragOver={e => { e.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)}
        onDrop={e => { e.preventDefault(); setDragging(false); if (!busy) pick(e.dataTransfer.files) }}>
        <Upload size={26} /><strong>{files.length ? files.map(f => f.name).join(', ') : 'Drop files here or click to choose'}</strong>
        <span>{files.length ? `${files.length} selected · ${(files.reduce((n, f) => n + f.size, 0) / 1048576).toFixed(1)} MB` : 'You can choose several at once'}</span>
        <input type="file" multiple accept={ACCEPT} disabled={busy} aria-label="Photo or video files" onChange={e => pick(e.target.files)} />
      </label>
      <div className="form-grid">
        <label>Parking facility<select value={facility} onChange={e => { setFacility(e.target.value); setCameraId('') }}>
          <option value="">Select a facility</option>{facilities.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select></label>
        <label>Capture start time (optional, local time)<input type="datetime-local" value={captureTime}
          onChange={e => setCaptureTime(e.target.value)} /></label>
        <label>Source camera (optional)<select value={cameraId} onChange={e => setCameraId(e.target.value)}>
          <option value="">No camera linked</option>{cameras.filter(c => String(c.facility_id) === facility)
            .map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      </div>
      <p className="help-text">For historical forecasts, supply the real capture start and link the source camera.</p>
      <label className="consent-line"><input type="checkbox" checked={privacyConsent} onChange={e => setPrivacyConsent(e.target.checked)} />
        I am authorized to process this CCTV recording and consent to temporary processing and the configured retention policy.</label>
      <button className="text-button" onClick={() => setAddingFacility(!addingFacility)}>
        {addingFacility ? 'Cancel facility creation' : 'Add a facility'}
      </button>
      {addingFacility && <form className="form-grid" onSubmit={createFacility}>
        <label>Facility name<input required maxLength={160} value={facilityName} onChange={e => setFacilityName(e.target.value)} /></label>
        <label>Address<input required maxLength={500} value={facilityAddress} onChange={e => setFacilityAddress(e.target.value)} /></label>
        <button className="primary-button" disabled={busy}>Save facility</button>
      </form>}
      {progress !== null && <div role="status">Uploading {progress}% <progress value={progress} max={100} /></div>}
      <div className="button-row"><button className="primary-button" disabled={busy || !files.length || !facility || !privacyConsent} onClick={() => void upload()}>{files.length > 1 ? `Upload ${files.length} files` : 'Upload'}</button></div>
      {!facilities.length && <p className="help-text">A parking facility must exist before uploading.</p>}
    </section>
    <section className="panel register-panel">
      <div className="panel-heading"><div className="panel-icon"><Film size={21} /></div>
        <div><h2>Your files</h2><p>Choose one to mark bays or see results</p></div></div>
      {!rows.length && <p className="help-text">Nothing uploaded yet.</p>}
      <div className="recording-list">{rows.map(r => <div className="recording-row" key={r.id}>
        <div><strong>{r.filename}</strong><p className="help-text">Facility #{r.facility_id} · {r.status}{r.bay_count ? ` · ${r.bay_count} bays marked` : ''}{r.media_kind === 'photo' ? '' : ` · ${r.sampled_frames} sampled frames`}{r.error ? ` · ${r.error}` : ''}</p></div>
        <div className="button-row">
          <button className="secondary-button" onClick={() => choose(r.id)}>View</button>
          {r.status === 'uploaded' && <button className="primary-button" disabled={busy || !privacyConsent} onClick={() => start(r.id)}>Start processing</button>}
          {!active(r) && <button className="text-button" disabled={busy} onClick={() => remove(r.id)}>Delete</button>}
        </div>
      </div>)}</div>
    </section>
    {current && <section className="panel register-panel" ref={results}>
      <div className="panel-heading"><div><h2>Results · {current.filename}</h2><p>{current.status} · Selected frame summary</p></div></div>
      <p className="help-text">Capture time: {current.capture_started_at
        ? new Date(current.capture_started_at).toLocaleString() : 'Not provided. Required for historical analytics.'}</p>
      <div className="inline-form"><label>Set capture start (local time)<input type="datetime-local"
        value={editCapture} onChange={e => setEditCapture(e.target.value)} /></label>
        <label>Source camera<select value={editCamera} onChange={e => setEditCamera(e.target.value)}>
          <option value="">Keep current camera</option>{cameras.filter(c => c.facility_id === current.facility_id)
            .map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <button className="secondary-button" disabled={!editCapture || busy} onClick={() => saveCapture(current.id)}>Save capture time</button></div>
      {current.error && <div className="notice error" role="alert">{current.error}</div>}
      {!active(current) && current.media_kind && (editing || current.status === 'uploaded' || current.status === 'error' ?
        <BayEditor key={current.id} recording={current} consent={privacyConsent} busy={busy} onSaved={saved} /> :
        <div className="button-row">
          <button className="secondary-button" onClick={() => setEditing(true)}><Grid3x3 size={15} /> {current.bay_count ? 'Change bays and analyse again' : 'Mark bays to find free spaces'}</button>
          {!!current.bay_count && <><button className="secondary-button" disabled={busy} onClick={() => void toMap(current.id)}>Update parking map</button>
            <a className="secondary-button" href={recordingApi.resultsCsv(current.id)}><Download size={15} /> Results CSV</a></>}
        </div>)}
      {active(current) && <div className="notice neutral" role="status">Analysing… {current.sampled_frames} pictures done.</div>}
      {playable(current) && current.status === 'completed' && <video className="recording-video" src={recordingApi.source(current.id)} poster={recordingApi.poster(current.id)} controls preload="none" />}
      {current.status === 'completed' && current.media_kind === 'video' && <RecordingTimeline id={current.id} samples={current.sampled_frames} />}
      <p className="help-text">{frame
        ? `Counts below match selected frame ${frame.frame_number} at ${frame.video_time_seconds.toFixed(2)}s.`
        : 'Counts will appear when a sampled frame is available.'}</p>
      <div className="result-kpis">
        <div><span>Detected spaces</span><strong>{frameSummary?.total ?? '—'}</strong></div>
        <div><span>Available</span><strong>{frameSummary?.available ?? '—'}</strong></div>
        <div><span>Occupied</span><strong>{frameSummary?.occupied ?? '—'}</strong></div>
        <div><span>Uncertain</span><strong>{frameSummary?.uncertain ?? '—'}</strong></div>
        {frame?.vehicles && <div><span>Vehicles seen</span><strong>{frame.vehicles.length}</strong></div>}
        <div><span>Occupied / detected</span><strong>{frameSummary?.percentage == null ? '—' : frameSummary.percentage.toFixed(1) + '%'}</strong></div>
      </div>
      <p className="help-text">Counts describe the selected frame. Uncertain candidates remain visible and are not counted as available.</p>
      {current.status === 'completed' && frame && frameSummary?.total === 0 && !frame.vehicles &&
        <div className="notice neutral">No parking bays were detected in selected frame {frame.frame_number} at {frame.video_time_seconds.toFixed(2)}s. Check the annotated frame and model suitability for this camera.</div>}
      {frame && <>
        <img className="recording-image" src={recordingApi.image(current.id, frame.frame_number)} alt="Annotated parking bays" />
        <div className="button-row">
          <button className="secondary-button" disabled={!frameIndex && !frameOffset} onClick={() => {
            if (frameIndex) setFrameIndex(i => i - 1)
            else { setFrameOffset(o => o - 100); setFrameIndex(99) }
          }}>Previous</button>
          <span>{frame.video_time_seconds.toFixed(2)}s · Frame {frame.frame_number}</span>
          <button className="secondary-button" disabled={frameOffset + frameIndex + 1 >= frameTotal} onClick={() => {
            if (frameIndex === 99) { setFrameOffset(o => o + 100); setFrameIndex(0) }
            else setFrameIndex(i => i + 1)
          }}>Next</button>
        </div>
        <div className="bay-results">{frame.spaces.map(s => <div className={s.status} key={s.space_id}>
          <b>{(current.bay_count ? s.space_id : s.space_id.slice(0, 8)) + ' · ' + s.status}</b>
          <small>{s.occupancy_confidence == null ? 'Too little to see' : `${(s.occupancy_confidence * 100).toFixed(0)}% sure`}</small>
        </div>)}</div>
      </>}
      {!frames.length && <p className="help-text">No sampled frames available yet.</p>}
    </section>}
    {current && <RecordingDiagnostics key={current.id} id={current.id} />}
  </>
}
