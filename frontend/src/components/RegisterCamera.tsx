import { useCallback, useState } from 'react'
import { cameraApi, errorMessage } from '../services/cameraApi'
import { usePolling } from '../hooks/usePolling'
import { ApiNotice } from './ApiNotice'

export function RegisterCamera({ onCreated, onCancel }: { onCreated: () => void; onCancel: () => void }) {
  const load = useCallback((signal: AbortSignal) => cameraApi.facilities(signal), [])
  const facilities = usePolling(load, 0)
  const [facility, setFacility] = useState('')
  const [name, setName] = useState('')
  const [type, setType] = useState('')
  const [url, setUrl] = useState('')
  const [capacity, setCapacity] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true); setError(null)
    try {
      await cameraApi.create({ facility_id: Number(facility), name: name.trim(), camera_type: type.trim(),
        parking_capacity: capacity ? Number(capacity) : null, stream_url: url.trim() || null })
      onCreated()
    } catch (err) { setError(err) }
    finally { setBusy(false) }
  }

  return <section className="panel register-panel">
    <h2>Register camera</h2>
    <ApiNotice loading={facilities.loading} error={facilities.error} retry={facilities.refresh} />
    {!facilities.loading && !facilities.error && facilities.data?.length === 0 &&
      <p className="help-text">Create a facility through the backend API before registering a camera.</p>}
    <form className="form-grid" onSubmit={submit}>
      <label>Facility<select required value={facility} onChange={e => setFacility(e.target.value)}>
        <option value="">Select facility</option>
        {facilities.data?.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
      </select></label>
      <label>Camera name<input required maxLength={120} value={name} onChange={e => setName(e.target.value)} /></label>
      <label>Camera type<input required maxLength={50} value={type} onChange={e => setType(e.target.value)} /></label>
      <label>Parking capacity<input type="number" min="1" max="100000" step="1" value={capacity} onChange={e => setCapacity(e.target.value)} /></label>
      <label className="full-width">RTSP URL (optional)<input type="password" autoComplete="off" value={url} onChange={e => setUrl(e.target.value)} placeholder="rtsp://…" /></label>
      <div className="button-row full-width">
        <button className="primary-button" disabled={busy || !facility || !!facilities.error}>{busy ? 'Registering…' : 'Register camera'}</button>
        <button type="button" className="secondary-button" onClick={onCancel}>Cancel</button>
      </div>
    </form>
    {error != null && <div className="notice error" role="alert">{errorMessage(error)}</div>}
  </section>
}
