import { useEffect, useState } from 'react'
import { apiUrl } from '../services/api'

type Sensor = { sensor_id: string; slot_id: number | null; slot_code: string; floor: string; camera_name?: string; source_type: string; sample_count_7d: number; transitions_7d: number; last_seen_at: string | null; flags: string[]; severity: string }
type Health = { counts: Record<string, number>; sensors: Sensor[]; methodology: string; window_days: number }

export function SensorHealthPanel({ facilityId }: { facilityId: number }) {
  const [data, setData] = useState<Health | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const c = new AbortController()
    setData(null); setError('')
    fetch(apiUrl(`/api/v1/sensors/health?facility_id=${facilityId}`), { signal: c.signal })
      .then(async r => { if (!r.ok) throw new Error('Sensor health could not be loaded.'); const body = await r.json() as Health
        if (!body?.counts || !Array.isArray(body.sensors)) throw new Error('Sensor health could not be loaded.')
        return body })
      .then(v => { if (!c.signal.aborted) setData(v) })
      .catch(e => { if (!c.signal.aborted) setError(e instanceof Error ? e.message : 'Sensor health could not be loaded.') })
    return () => c.abort()
  }, [facilityId])
  return <section className="panel register-panel"><h2>Sensor health</h2>
    {error && <p role="alert" className="notice error">{error}</p>}
    {!data && !error && <p role="status">Checking slot sensor history…</p>}
    {data && <>
      <div className="recording-list">{Object.entries(data.counts).map(([name, count]) =>
        <div className="recording-row" key={name}><span>{name.replace(/_/g, ' ')}</span><strong>{count}</strong></div>)}</div>
      {data.sensors.filter(s => s.flags.length).length ? <details><summary>Show {data.sensors.filter(s => s.flags.length).length} flagged bays</summary>{data.sensors.filter(s => s.flags.length).map(s =>
        <div className="recording-row" key={s.sensor_id}><span>{s.source_type === 'camera_detected_bay' ? `${s.camera_name} · Bay ${s.slot_code}` : `Level ${s.floor} · ${s.slot_code}`}</span>
          <strong>{s.flags.map(x => x.replace(/_/g, ' ')).join(', ')}</strong></div>)}</details>
        : <p className="help-text">No suspect sensors found among {data.sensors.length} configured slots.</p>}
      <p className="help-text">{data.methodology} A lack of occupancy records can mean the slot is unmonitored, not a failed sensor.</p>
    </>}
  </section>
}
