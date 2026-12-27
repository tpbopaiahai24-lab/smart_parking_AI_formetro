import { useState } from 'react'
import { cameraApi, errorMessage } from '../services/cameraApi'

export function RegisterFacility({ onCancel, onCreated }: { onCancel: () => void; onCreated: () => void }) {
  const [name, setName] = useState('')
  const [address, setAddress] = useState('')
  const [latitude, setLatitude] = useState('')
  const [longitude, setLongitude] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try {
      await cameraApi.createFacility(name.trim(), address.trim(), latitude ? Number(latitude) : undefined,
        longitude ? Number(longitude) : undefined)
      onCreated()
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }
  return <section className="panel register-panel"><h2>Register facility</h2>
    <form className="form-grid" onSubmit={submit}>
      <label>Facility name<input required maxLength={160} value={name} onChange={e => setName(e.target.value)} /></label>
      <label>Address<input required maxLength={500} value={address} onChange={e => setAddress(e.target.value)} /></label>
      <label>Latitude (optional)<input type="number" min="-90" max="90" step="any" value={latitude} onChange={e => setLatitude(e.target.value)} /></label>
      <label>Longitude (optional)<input type="number" min="-180" max="180" step="any" value={longitude} onChange={e => setLongitude(e.target.value)} /></label>
      <p className="help-text full-width">Coordinates enable Open-Meteo weather context and destination arrival estimates.</p>
      {error && <div className="notice error full-width" role="alert">{error}</div>}
      <div className="button-row full-width"><button className="primary-button" disabled={busy}>{busy ? 'Saving…' : 'Save facility'}</button>
        <button className="secondary-button" type="button" onClick={onCancel}>Cancel</button></div>
    </form>
  </section>
}
