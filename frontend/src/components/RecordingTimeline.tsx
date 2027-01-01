import { useEffect, useState } from 'react'
import { recordingApi, type Timeline } from '../services/recordingApi'

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`

export function RecordingTimeline({ id, samples }: { id: string; samples: number }) {
  const [data, setData] = useState<Timeline | null>(null)
  useEffect(() => {
    let alive = true
    recordingApi.timeline(id).then(t => { if (alive) setData(t) }).catch(() => undefined)
    return () => { alive = false }
  }, [id, samples])
  const points = data?.points ?? []
  if (!data || points.length < 2) return null
  const bays = points.some(p => p.available + p.occupied + p.uncertain > 0)
  const value = (p: Timeline['points'][number]) => bays ? p.occupied : p.vehicles ?? 0
  const top = Math.max(1, ...points.map(p => bays ? p.available + p.occupied + p.uncertain : p.vehicles ?? 0))
  const end = points[points.length - 1].seconds || 1
  const x = (s: number) => 40 + s / end * 640, y = (v: number) => 150 - v / top * 130
  const line = points.map(p => `${x(p.seconds)},${y(value(p))}`).join(' ')
  return <div className="timeline">
    <h3>{bays ? 'Occupied bays over time' : 'Vehicles over time'}</h3>
    <svg viewBox="0 0 700 175" role="img" aria-label={bays ? 'Occupied bays over the video' : 'Vehicles over the video'}>
      {[0, top].map(v => <g key={v}><line x1="40" x2="680" y1={y(v)} y2={y(v)} stroke="var(--border)" /><text x="32" y={y(v) + 4} textAnchor="end" fontSize="11" fill="var(--muted)">{v}</text></g>)}
      <polygon points={`40,150 ${line} ${x(end)},150`} fill="var(--accent-soft)" />
      <polyline points={line} fill="none" stroke="var(--accent)" strokeWidth="2.5" />
      <text x="40" y="170" fontSize="11" fill="var(--muted)">0:00</text><text x="680" y="170" textAnchor="end" fontSize="11" fill="var(--muted)">{clock(end)}</text>
    </svg>
    {bays && <><h3>Arrivals and departures ({data.event_count})</h3>
      {!data.events.length ? <p className="help-text">No bay changed during this video.</p> :
        <ul className="events">{data.events.map((e, i) => <li key={i} className={e.status}><b>{clock(e.seconds)}</b> Bay {e.bay} {e.status === 'occupied' ? 'was taken' : 'became free'}</li>)}</ul>}</>}
  </div>
}
