import { useSearchParams } from 'react-router-dom'
import { Link } from 'react-router-dom'
import { Activity, CarFront, Clock3, ParkingSquare, Video } from 'lucide-react'
import { useCameras } from '../hooks/useCameras'
import { useMonitoring } from '../hooks/useCameraState'
import { ApiNotice } from '../components/ApiNotice'
import { PreviewImage } from '../components/PreviewImage'
import { StateBadge } from '../components/StateBadge'
import type { Camera } from '../types/camera'

function Monitor({ camera }: { camera: Camera }) {
  const state = useMonitoring(camera.id)
  const data = state.error ? null : state.data
  const estimate = data?.estimate
  const updated = estimate ? new Date(estimate.observed_at) : null
  return <>
    <ApiNotice loading={state.loading} error={state.error} retry={state.refresh} />
    {data?.processing.error && <div className="notice error" role="alert">{data.processing.error}</div>}
    <div className="monitor-grid">
      <section className="panel monitor-preview">
        <div className="panel-heading"><div className="panel-icon"><Video size={21} /></div>
          <div><h2>Annotated preview</h2><p>Latest processed frame</p></div></div>
        <PreviewImage blob={data?.preview ?? null} />
        <div className="monitor-meta">
          <span>Connection <StateBadge state={data?.connection.camera_connected ? 'online' : 'offline'}
            label={data?.connection.camera_connected === true ? 'Connected' : data?.connection.camera_connected === false ? 'Disconnected' : 'No live connection'} /></span>
          <span>Processing <StateBadge state={data?.processing.status ?? 'idle'} label={data?.processing.status ?? 'Unknown'} /></span>
        </div>
        {data?.processing.source_kind === 'upload' && <p className="help-text">Recorded video processing</p>}
      </section>
      <section className="panel monitor-stats">
        <div className="panel-heading"><div className="panel-icon"><Activity size={21} /></div>
          <div><h2>Camera estimate</h2><p>Camera-level occupancy estimate</p></div></div>
        <div className="metric-list">
          <div><span><CarFront size={18} /> Detected vehicles</span><strong>{data?.detections ? data.detections.detections.length : '—'}</strong></div>
          <div><span><ParkingSquare size={18} /> Estimated occupied</span><strong>{estimate?.parked_count ?? '—'}</strong></div>
          <div><span><ParkingSquare size={18} /> Estimated available</span><strong>{estimate?.available_estimate ?? '—'}</strong></div>
          <div><span>Configured capacity</span><strong>{camera.parking_capacity ?? 'Not set'}</strong></div>
        </div>
        <div className="updated"><Clock3 size={16} /> {updated && !Number.isNaN(updated.getTime())
          ? `Estimate updated ${updated.toLocaleString()}` : 'No estimate timestamp available'}</div>
        {estimate && <p className="help-text">Source: {estimate.source_kind === 'upload' ? 'Recorded video' : 'RTSP'}.
          {' '}This estimate does not identify individual parking spaces.</p>}
        {!estimate && <p className="help-text">Waiting for an occupancy estimate from this camera.</p>}
      </section>
    </div>
  </>
}

export function LiveParkingPage() {
  const cameras = useCameras()
  const [params, setParams] = useSearchParams()
  const requested = Number(params.get('camera'))
  const selected = cameras.data?.find(c => c.id === requested) ?? cameras.data?.[0]
  return <>
    <div className="page-heading">
      <div className="eyebrow section-eyebrow">PARKING OPERATIONS</div>
      <h1>Live parking monitoring</h1><p>Review vehicle detections and camera-level occupancy estimates.</p>
    </div>
    <ApiNotice loading={cameras.loading} error={cameras.error} retry={cameras.refresh} />
    {!cameras.error && !cameras.loading && !selected && <section className="panel workspace-empty">
      <div className="empty-icon"><Video size={27} /></div><h2>No registered cameras</h2>
      <Link className="panel-link" to="/cctv-cameras">Manage cameras →</Link>
    </section>}
    {!cameras.error && selected && <>
      <div className="panel selector-panel">
        <label>Camera<select value={selected.id} onChange={e => setParams({ camera: e.target.value }, { replace: true })}>
          {cameras.data?.map(c => <option key={c.id} value={c.id}>{c.name} · Facility #{c.facility_id}</option>)}
        </select></label>
        <Link className="text-button" to="/cctv-cameras">Manage cameras →</Link>
      </div>
      <Monitor key={selected.id} camera={selected} />
    </>}
  </>
}
