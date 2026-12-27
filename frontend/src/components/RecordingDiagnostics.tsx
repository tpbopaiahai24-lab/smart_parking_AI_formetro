import { useEffect, useState } from 'react'
import { apiUrl } from '../services/api'

type Counts = { boxes: number; accepted: number; rejected: number }
type Variant = { boxes: number; accepted: number; rejections: Record<string, number> }
type Diagnostic = {
  status: 'idle' | 'running' | 'completed' | 'error'
  error: string | null
  sampled_frames?: number
  totals?: Record<string, Counts>
  probe_confidence_bins?: number[]
  frames?: { frame_number: number; seconds: number; variants: Record<string, Variant> }[]
}
async function request<T>(path: string, method = 'GET'): Promise<T> {
  const response = await fetch(apiUrl('/api/v1/recordings/' + path), { method, cache: 'no-store' })
  if (!response.ok) throw new Error('Diagnostics request failed (' + response.status + ').')
  return response.json() as Promise<T>
}

export function RecordingDiagnostics({ id }: { id: string }) {
  const [enabled, setEnabled] = useState(false)
  const [data, setData] = useState<Diagnostic | null>(null)
  const [error, setError] = useState('')
  const [interval, setIntervalValue] = useState('1')
  const [frame, setFrame] = useState(0)
  const [starting, setStarting] = useState(false)
  useEffect(() => {
    if (import.meta.env.VITE_ENABLE_DEVELOPER_DIAGNOSTICS !== 'true') return
    let alive = true
    request<{ enabled: boolean }>('diagnostics/settings').then(s => { if (alive) setEnabled(s.enabled) }).catch(() => {})
    return () => { alive = false }
  }, [])
  useEffect(() => {
    if (!enabled) return
    let alive = true
    const refresh = () => request<Diagnostic>(id + '/diagnostics').then(d => { if (alive) setData(d) })
      .catch(e => { if (alive) setError(e.message) })
    void refresh()
    const timer = window.setInterval(refresh, 3000)
    return () => { alive = false; window.clearInterval(timer) }
  }, [enabled, id])
  async function start() {
    setError(''); setStarting(true)
    try {
      await request(id + '/diagnostics?interval=' + encodeURIComponent(interval), 'POST')
      setData({ status: 'running', error: null }); setFrame(0)
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not start diagnostics.') }
    finally { setStarting(false) }
  }
  if (!enabled) return null
  const selected = data?.frames?.[frame]
  return <section className="panel register-panel">
    <div className="panel-heading"><div><h2>Developer diagnostics</h2>
      <p>Read-only probes. Results do not change production settings.</p></div></div>
    <div className="button-row diagnostic-controls">
      <label>Sample interval (seconds) <input type="number" min="0.1" max="60" step="0.1"
        value={interval} onChange={e => setIntervalValue(e.target.value)} /></label>
      <button className="primary-button" disabled={starting || data?.status === 'running' ||
        !interval || Number(interval) < .1 || Number(interval) > 60} onClick={start}>Run diagnostics</button>
    </div>
    {(error || data?.error) && <div className="notice error" role="alert">{error || data?.error}</div>}
    <p className="help-text">Status: {data?.status ?? 'loading'}</p>
    {data?.status === 'completed' && <>
      <p>Frames processed: {data.sampled_frames}</p>
      <div className="metric-list">{Object.entries(data.totals ?? {}).map(([name, count]) =>
        <div key={name}><span>{name.replace(/_/g, ' ')}</span>
          <strong>{count.boxes} candidates · {count.accepted} accepted · {count.rejected} rejected</strong></div>)}</div>
      <p className="help-text">Probe confidence histogram (0–0.1 through 0.9–1): {data.probe_confidence_bins?.join(' · ')}</p>
      {selected && <>
        <label>Diagnostic frame<select value={frame} onChange={e => setFrame(Number(e.target.value))}>
          {data.frames?.map((f, i) => <option key={f.frame_number} value={i}>{f.seconds.toFixed(2)}s · #{f.frame_number}</option>)}
        </select></label>
        <img className="recording-image" alt="Diagnostic masks and boxes, cyan accepted and red rejected"
          src={apiUrl('/api/v1/recordings/' + id + '/diagnostics/images/' + selected.frame_number)} />
        <p className="help-text">Cyan indicates accepted polygons. Red indicates rejected candidates.</p>
        {Object.entries(selected.variants).map(([name, v]) => <p className="help-text" key={name}>
          {name}: {v.boxes} candidates, {v.accepted} accepted. Rejections: {JSON.stringify(v.rejections)}
        </p>)}
      </>}
      <a className="panel-link" href={apiUrl('/api/v1/recordings/' + id + '/diagnostics/report')}>Download detailed report</a>
    </>}
  </section>
}
