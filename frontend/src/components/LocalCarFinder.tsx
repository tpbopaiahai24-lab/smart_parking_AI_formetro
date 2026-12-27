import { useEffect, useRef, useState } from 'react'
import { clearLocalCars, deleteLocalCar, listLocalCars, purgeExpiredLocalCars, saveLocalCar, type LocalCarRecord } from '../services/localCarFinder'
import { apiUrl } from '../services/api'

type ServerPrivacy = { automatic_recording_retention_days: number; automatic_recording_retention_enabled: boolean; recordings: string; plate_ocr: string; limits: string }

function Photo({ blob }: { blob: Blob }) {
  const [url, setUrl] = useState('')
  useEffect(() => { const value = URL.createObjectURL(blob); setUrl(value); return () => URL.revokeObjectURL(value) }, [blob])
  return url ? <img className="car-memory-photo" src={url} alt="Saved parking photo" /> : null
}

export function LocalCarFinder() {
  const [consent, setConsent] = useState(localStorage.getItem('smartpark-local-car-consent-v1') === 'yes')
  const [retention, setRetention] = useState(Number(localStorage.getItem('smartpark-local-car-retention-v1') || 30))
  const [records, setRecords] = useState<LocalCarRecord[]>([])
  const [facility, setFacility] = useState('')
  const [level, setLevel] = useState('')
  const [space, setSpace] = useState('')
  const [notes, setNotes] = useState('')
  const [photo, setPhoto] = useState<File | null>(null)
  const [walking, setWalking] = useState(false)
  const [steps, setSteps] = useState(0)
  const [heading, setHeading] = useState<number | null>(null)
  const [message, setMessage] = useState('')
  const [serverPrivacy, setServerPrivacy] = useState<ServerPrivacy | null>(null)
  const [error, setError] = useState('')
  const lastStepAt = useRef(0)
  const lastMagnitude = useRef(0)
  useEffect(() => { purgeExpiredLocalCars(retention).then(() => listLocalCars().then(setRecords)).catch(() => setError('Browser storage is unavailable.')) }, [retention])
  useEffect(() => { const c = new AbortController(); fetch(apiUrl('/api/v1/privacy/report'), { signal: c.signal }).then(r => r.ok ? r.json() as Promise<ServerPrivacy> : Promise.reject())
    .then(setServerPrivacy).catch(() => undefined); return () => c.abort() }, [])
  useEffect(() => {
    if (!walking) return
    const motion = (event: DeviceMotionEvent) => {
      const a = event.acceleration
      if (!a || a.x == null || a.y == null || a.z == null) return
      const magnitude = Math.hypot(a.x, a.y, a.z)
      const now = Date.now()
      if (magnitude > 1.2 && lastMagnitude.current <= 1.2 && now - lastStepAt.current > 300) {
        setSteps(v => v + 1); lastStepAt.current = now
      }
      lastMagnitude.current = magnitude
    }
    const orient = (event: DeviceOrientationEvent) => { if (event.alpha != null) setHeading(Math.round(event.alpha)) }
    window.addEventListener('devicemotion', motion); window.addEventListener('deviceorientation', orient)
    return () => { window.removeEventListener('devicemotion', motion); window.removeEventListener('deviceorientation', orient) }
  }, [walking])
  async function beginWalk() {
    setError('')
    try {
      const ctor = window.DeviceMotionEvent as typeof DeviceMotionEvent & { requestPermission?: () => Promise<string> }
      if (ctor.requestPermission && await ctor.requestPermission() !== 'granted') throw new Error('Motion sensor permission was not granted.')
      setSteps(0); setHeading(null); lastMagnitude.current = 0; setWalking(true)
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not start phone motion sensors.') }
  }
  async function refresh() { setRecords((await listLocalCars()).sort((a, b) => b.created_at.localeCompare(a.created_at))) }
  async function save(e: React.FormEvent) {
    e.preventDefault(); setError(''); setMessage('')
    if (!consent) { setError('Enable local parking memory and accept the consent notice first.'); return }
    if (photo && photo.size > 5 * 1024 * 1024) { setError('Choose a photo smaller than 5 MB.'); return }
    try {
      await saveLocalCar({ id: crypto.randomUUID(), created_at: new Date().toISOString(), facility: facility.trim(),
        level: level.trim(), space: space.trim(), notes: notes.trim(), photo,
        away_steps: steps || null, away_heading: heading })
      setFacility(''); setLevel(''); setSpace(''); setNotes(''); setPhoto(null); setWalking(false); setSteps(0)
      await refresh(); setMessage('Saved on this device. It was not sent to the SmartPark server.')
    } catch { setError('Could not save to this browser. Check available device storage.') }
  }
  async function exportReport() {
    const details = records.map(({ photo: image, ...row }) => ({ ...row, photo_saved: !!image, photo_bytes: image?.size ?? 0 }))
    const report = { created_at: new Date().toISOString(), storage: 'This browser IndexedDB only', retention_days: retention,
      consent_enabled: consent, server_policy: serverPrivacy, records: details, photos_are_excluded_from_export: true }
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = 'smartpark-privacy-report.json'; a.click(); URL.revokeObjectURL(url)
  }
  async function remove(id: string) { await deleteLocalCar(id); await refresh() }
  async function clearAll() { await clearLocalCars(); await refresh(); setMessage('All local car-finder records and photos were deleted.') }
  return <section className="panel register-panel local-car-finder">
    <h2>Private car finder · this browser only</h2>
    <p className="help-text">Save your facility, level, space, notes and an optional photo. Data stays in this browser and expires automatically after the selected retention period.</p>
    <div className="privacy-consent"><label><input type="checkbox" checked={consent} onChange={e => {
      const value = e.target.checked; setConsent(value); localStorage.setItem('smartpark-local-car-consent-v1', value ? 'yes' : 'no')
    }} /> I consent to store my car-finding details and optional photo on this device.</label>
      <p>SmartPark does not upload these local records. Unchecking consent stops new saves; use “Delete all local data” to remove saved records and photos.</p></div>
    <form className="parking-form" onSubmit={save}>
      <label>Facility / landmark<input maxLength={160} value={facility} onChange={e => setFacility(e.target.value)} required /></label>
      <label>Level<input maxLength={40} value={level} onChange={e => setLevel(e.target.value)} placeholder="e.g. B2" /></label>
      <label>Bay / row<input maxLength={60} value={space} onChange={e => setSpace(e.target.value)} placeholder="e.g. C-18" /></label>
      <label>Notes<textarea maxLength={500} value={notes} onChange={e => setNotes(e.target.value)} /></label>
      <label>Optional photo (max 5 MB)<input type="file" accept="image/*" capture="environment" onChange={e => setPhoto(e.target.files?.[0] ?? null)} /></label>
      <div className="motion-panel"><strong>Phone motion assist</strong><p className="help-text">Start before walking away from your car. Step count and compass samples stay in this browser and give a rough return distance and direction.</p>
        {walking ? <button type="button" className="secondary-button" onClick={() => setWalking(false)}>Stop motion recording · {steps} steps</button>
          : <button type="button" className="secondary-button" disabled={!consent} onClick={beginWalk}>Record walk-away with phone sensors</button>}
        {heading != null && <small>Last compass heading {heading}° · estimated walk {Math.round(steps * .72)} m</small>}
      </div>
      <button className="primary-button" type="submit" disabled={!consent}>Save private car location</button>
    </form>
    {error && <p role="alert" className="notice error">{error}</p>}{message && <p role="status" className="notice success">{message}</p>}
    <div className="privacy-report"><h3>Privacy report</h3><p>{records.length} saved records · {records.filter(r => r.photo).length} photos · stored only in this browser.</p>
      {serverPrivacy && <p>Server CCTV retention: {serverPrivacy.automatic_recording_retention_enabled ? `${serverPrivacy.automatic_recording_retention_days} days` : 'disabled'} · {serverPrivacy.recordings} {serverPrivacy.plate_ocr}</p>}
      <label>Automatic deletion after <select value={retention} onChange={e => {
        const days = Number(e.target.value); setRetention(days); localStorage.setItem('smartpark-local-car-retention-v1', String(days))
      }}><option value={7}>7 days</option><option value={30}>30 days</option><option value={90}>90 days</option></select></label>
      <div className="button-row"><button type="button" className="secondary-button" onClick={exportReport}>Download privacy report</button>
        <button type="button" className="secondary-button" onClick={clearAll} disabled={!records.length}>Delete all local data</button></div>
    </div>
    {records.map(record => <article className="parking-entry" key={record.id}><strong>{record.facility} · {record.level || 'level not set'}</strong>
      {record.space && <p>Bay / row {record.space}</p>}{record.notes && <p>{record.notes}</p>}
      {record.photo && <Photo blob={record.photo} />}
      {record.away_steps != null && <p>Recorded walk-away: about {Math.round(record.away_steps * .72)} m ({record.away_steps} steps). Compass sample {record.away_heading == null ? 'unavailable' : `${record.away_heading}°`}. Sensor estimate only.</p>}
      <small>Saved {new Date(record.created_at).toLocaleString()}</small>
      <button type="button" className="secondary-button" onClick={() => remove(record.id)}>Delete this record</button>
    </article>)}
  </section>
}
