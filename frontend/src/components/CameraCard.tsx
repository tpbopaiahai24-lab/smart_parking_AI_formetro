import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Cctv, Play, Square, Upload, MonitorPlay } from 'lucide-react'
import type { Camera } from '../types/camera'
import { cameraApi, errorMessage, isActive } from '../services/cameraApi'
import { useCameraState } from '../hooks/useCameraState'
import { ApiNotice } from './ApiNotice'
import { StateBadge } from './StateBadge'

export function CameraCard({ camera, onChange }: { camera: Camera; onChange: () => void }) {
  const state = useCameraState(camera.id)
  const [capacity, setCapacity] = useState(camera.parking_capacity?.toString() ?? '')
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [actionError, setActionError] = useState<unknown>(null)
  const [privacyConsent, setPrivacyConsent] = useState(false)
  const processing = state.data?.processing
  const active = isActive(processing?.status)
  const disabled = busy || !!state.error || !processing

  useEffect(() => { setCapacity(camera.parking_capacity?.toString() ?? '') }, [camera.parking_capacity])

  async function act(action: () => Promise<unknown>, success: string) {
    setBusy(true); setMessage(''); setActionError(null)
    try {
      await action()
      setMessage(success)
      state.refresh()
      onChange()
    } catch (error) { setActionError(error) }
    finally { setBusy(false) }
  }

  function saveCapacity(event: React.FormEvent) {
    event.preventDefault()
    const value = Number(capacity)
    if (!Number.isInteger(value) || value < 1 || value > 100000) {
      setActionError(new Error('Enter a whole number between 1 and 100,000.')); return
    }
    void act(() => cameraApi.capacity(camera.id, value), 'Capacity updated.')
  }

  const connection = state.data?.connection
  const connectionLabel = connection?.camera_connected === true ? 'Connected'
    : connection?.camera_connected === false ? 'Disconnected'
    : 'No live connection'

  return <section className="panel camera-card">
    <div className="camera-card-heading">
      <div className="panel-icon"><Cctv size={21} /></div>
      <div className="camera-title"><h2>{camera.name}</h2><p>{camera.camera_type} · Facility #{camera.facility_id}</p></div>
      <Link className="text-button" to={`/live-parking?camera=${camera.id}`}><MonitorPlay size={16} /> Monitor</Link>
    </div>
    <ApiNotice loading={state.loading} error={state.error} retry={state.refresh} />
    {!state.error && <div className="camera-states">
      <div><small>Connection</small><StateBadge state={connection?.camera_connected ? 'online' : 'offline'} label={connectionLabel} /></div>
      <div><small>Processing</small><StateBadge state={processing?.status ?? 'idle'} label={processing?.status ?? 'Unknown'} /></div>
      <div><small>Capacity</small><strong>{camera.parking_capacity == null ? 'Not set' : `${camera.parking_capacity} vehicles`}</strong></div>
    </div>}
    {connection?.stored_status === 'error' && !state.error && <div className="notice error">Camera status reports an error.</div>}
    {processing?.error && !state.error && <div className="notice error" role="alert">{processing.error}</div>}
    <form className="inline-form" onSubmit={saveCapacity}>
      <label>Parking capacity<input type="number" min="1" max="100000" step="1" value={capacity} onChange={e => setCapacity(e.target.value)} required /></label>
      <button className="secondary-button" disabled={disabled || active}>Save capacity</button>
    </form>
    <div className="camera-actions">
      <div className="upload-control">
        <label>Recorded video<input type="file" accept=".mp4,.avi,.mov,.mkv,video/*" disabled={disabled || active} onChange={e => setFile(e.target.files?.[0] ?? null)} /></label>
        <button className="secondary-button" disabled={disabled || active || !file || !privacyConsent}
          onClick={() => file && void act(() => cameraApi.upload(camera.id, file), 'Video processing started.')}><Upload size={16} /> Upload &amp; start</button>
      </div>
      <div className="button-row">
        <button className="primary-button" disabled={disabled || active || !camera.stream_url || !privacyConsent}
          onClick={() => void act(() => cameraApi.rtsp(camera.id), 'RTSP processing requested.')}><Play size={16} /> Start RTSP</button>
        <button className="secondary-button" disabled={disabled || !active || processing?.status === 'stopping'}
          onClick={() => void act(() => cameraApi.stop(camera.id), 'Stop requested.')}><Square size={15} /> Stop</button>
      </div>
      <label className="consent-line"><input type="checkbox" checked={privacyConsent} onChange={e => setPrivacyConsent(e.target.checked)} />
        I am authorized to process this video or camera feed and consent to temporary processing and the configured retention policy.</label>
      {!camera.stream_url && <p className="help-text">No RTSP URL is configured for this camera.</p>}
    </div>
    {message && <div className="notice success" role="status">{message}</div>}
    {actionError != null && <div className="notice error" role="alert">{errorMessage(actionError)}</div>}
  </section>
}
