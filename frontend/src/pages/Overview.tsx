import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import { Building2, CarFront, Cctv, CircleCheck, ParkingSquare } from 'lucide-react'
import { Hero } from '../components/Hero'
import { navigation } from '../components/navigation'
import { useCameras } from '../hooks/useCameras'
import { usePolling } from '../hooks/usePolling'
import { parkingApi, type FacilityOccupancy } from '../services/parkingApi'

function tally(rows: FacilityOccupancy[]) {
  const sum = (key: 'available' | 'occupied' | 'unknown') => rows.reduce((n, r) => n + r[key], 0)
  const available = sum('available'), occupied = sum('occupied'), unknown = sum('unknown')
  return { total: available + occupied + unknown, available, occupied, unknown }
}
type Tally = ReturnType<typeof tally>

function Bar({ t }: { t: Tally }) {
  const width = (n: number) => ({ width: `${t.total ? n / t.total * 100 : 0}%` })
  return <div className="occ-bar" aria-hidden="true">
    <span style={{ ...width(t.occupied), background: 'var(--bad)' }} />
    <span style={{ ...width(t.available), background: 'var(--good)' }} />
  </div>
}

function Donut({ t }: { t: Tally }) {
  const known = t.available + t.occupied
  const share = (n: number) => t.total ? n / t.total * 100 : 0
  return <>
    <svg className="donut" viewBox="0 0 42 42" role="img" aria-label={`${t.occupied} occupied, ${t.available} free, ${t.unknown} unknown`}>
      <circle cx="21" cy="21" r="15.915" fill="none" stroke="var(--border)" strokeWidth="5" />
      <circle cx="21" cy="21" r="15.915" fill="none" stroke="var(--bad)" strokeWidth="5" strokeDasharray={`${share(t.occupied)} 100`} transform="rotate(-90 21 21)" />
      <circle cx="21" cy="21" r="15.915" fill="none" stroke="var(--good)" strokeWidth="5" strokeDasharray={`${share(t.available)} 100`} strokeDashoffset={-share(t.occupied)} transform="rotate(-90 21 21)" />
      <text x="21" y="21" textAnchor="middle" fontSize="7" fontWeight="800">{known ? Math.round(t.occupied / known * 100) + '%' : '—'}</text>
      <text x="21" y="27" textAnchor="middle" fontSize="3">occupied</text>
    </svg>
    <div className="legend"><span><i style={{ background: 'var(--bad)' }} />Occupied {t.occupied}</span>
      <span><i style={{ background: 'var(--good)' }} />Free {t.available}</span>
      <span><i style={{ background: 'var(--border)' }} />Unknown {t.unknown}</span></div>
  </>
}

export function Overview() {
  const cameras = useCameras()
  const load = useCallback((signal: AbortSignal) => parkingApi.occupancy(signal), [])
  const layout = usePolling(load, 15000)
  const data = layout.error ? null : layout.data
  const cameraMessage = cameras.error ? 'Camera data unavailable' : cameras.loading ? 'Loading cameras…'
    : cameras.data?.length ? `${cameras.data.length} registered ${cameras.data.length === 1 ? 'camera' : 'cameras'}` : 'No registered cameras'
  const total = tally(data ?? [])
  const stats = [
    { label: 'Facilities', value: data?.length, icon: Building2, tone: '', to: '/parking-map' },
    { label: 'Total bays', value: data && total.total, icon: ParkingSquare, tone: '', to: '/parking-map' },
    { label: 'Marked free', value: data && total.available, icon: CircleCheck, tone: 'good', to: '/parking-map' },
    { label: 'Marked occupied', value: data && total.occupied, icon: CarFront, tone: 'bad', to: '/gate' },
  ]
  return <>
    <Hero />
    <div className="stat-grid">{stats.map(({ label, value, icon: Icon, tone, to }) =>
      <Link className={'panel stat ' + tone} to={to} key={label}><div className="panel-icon"><Icon size={21} /></div>
        <div><small>{label}</small><strong>{value ?? '—'}</strong></div></Link>)}</div>
    {layout.error != null && <div className="notice error" role="alert">Parking data unavailable.
      <button className="text-button" onClick={layout.refresh}>Retry</button></div>}
    <div className="dash-grid">
      <section className="panel"><div className="panel-heading"><h2>Bay status</h2></div><Donut t={total} /></section>
      <section className="panel"><div className="panel-heading"><div><h2>Facilities</h2><p>Bay status as currently recorded</p></div></div>
        {data && !data.length && <p className="help-text">No facilities yet. Register one under CCTV Cameras.</p>}
        {data?.map(f => {
          const t = tally([f])
          return <div className="facility-line" key={f.facility_id}>
            <header><Link className="panel-link" to={`/parking-map?facility=${f.facility_id}`}>{f.name}</Link>
              <strong>{t.total ? `${t.available} free of ${t.total}` : 'No bays'}</strong></header>
            <Bar t={t} /><small>{f.address}</small>
          </div>
        })}
      </section>
    </div>
    <section className="panel">
      <div className="panel-heading"><div className="panel-icon"><Cctv size={21} /></div><div><h2>CCTV cameras</h2><p>{cameraMessage}</p></div></div>
      <div className="quick-grid">{navigation.filter(n => ['/live-parking', '/cctv-cameras', '/recordings', '/analytics'].includes(n.path))
        .map(({ label, path, icon: Icon, description }) => <Link className="panel quick" to={path} key={path}>
          <Icon size={20} /> <strong>{label}</strong><p>{description}</p></Link>)}</div>
    </section>
  </>
}
