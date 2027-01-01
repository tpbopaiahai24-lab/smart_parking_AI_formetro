import { useEffect, useState } from 'react'
import { analyticsApi, type Heatmap } from '../services/analyticsApi'

const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export function BusyHours({ facilityId, bounds: [start, end] }: { facilityId: number; bounds: readonly [string, string] }) {
  const [data, setData] = useState<Heatmap | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const c = new AbortController()
    setData(null); setFailed(false)
    analyticsApi.heatmap(facilityId, start, end, c.signal).then(d => { if (!c.signal.aborted) setData(d) })
      .catch(() => { if (!c.signal.aborted) setFailed(true) })
    return () => c.abort()
  }, [facilityId, start, end])
  const known = data?.cells?.flatMap((row, d) => row.flatMap((v, h) => v === null ? [] : [{ d, h, v }])) ?? []
  const busiest = known.length ? known.reduce((a, b) => b.v > a.v ? b : a) : null
  const quiet = known.length ? known.reduce((a, b) => b.v < a.v ? b : a) : null
  const name = (c: { d: number; h: number; v: number }) => `${days[c.d]} ${String(c.h).padStart(2, '0')}:00 (${Math.round(c.v)}%)`
  return <section className="panel register-panel"><h2>Busy hours</h2>
    {failed && <p className="help-text">Busy hours could not be loaded.</p>}
    {busiest && quiet && <p className="help-text">Busiest: {name(busiest)} · Quietest: {name(quiet)} · Your local time ({data!.timezone}).</p>}
    {data?.cells && <div className="table-wrap"><table className="heatmap"><thead><tr><th scope="col">Day</th>{Array.from({ length: 24 }, (_, h) => <th scope="col" key={h}>{h}</th>)}</tr></thead>
      <tbody>{data.cells.map((row, d) => <tr key={d}><th scope="row">{days[d]}</th>{row.map((v, h) =>
        <td key={h} title={v === null ? 'No data' : `${days[d]} ${h}:00 · ${v.toFixed(0)}% occupied`}
          style={v === null ? undefined : { background: `color-mix(in srgb, var(--heat) ${Math.round(6 + v * .94)}%, var(--surface))`, color: v > 55 ? '#fff' : 'var(--text)' }}>
          {v === null ? '' : Math.round(v)}</td>)}</tr>)}</tbody></table></div>}
  </section>
}
