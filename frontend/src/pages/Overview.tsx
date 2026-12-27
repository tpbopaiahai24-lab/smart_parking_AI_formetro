import { ParkingSquare, Cctv, CarFront, Video } from 'lucide-react'
import { Hero } from '../components/Hero'
import { EmptyCard } from '../components/EmptyCard'
import { useCameras } from '../hooks/useCameras'

export function Overview() {
  const cameras = useCameras()
  const cameraMessage = cameras.error ? 'Camera data unavailable' : cameras.loading ? 'Loading cameras…'
    : cameras.data?.length ? `${cameras.data.length} registered ${cameras.data.length === 1 ? "camera" : "cameras"}` : 'No registered cameras'
  return <>
    <Hero />
    <div className="section-heading"><div><div className="eyebrow section-eyebrow">WORKSPACE OVERVIEW</div><h2>Parking operations</h2></div></div>
    <div className="card-grid">
      <EmptyCard title="Parking availability" subtitle="Camera-level estimates" icon={ParkingSquare} emptyIcon={CarFront}
        message="View parking estimates" detail="Select a camera to review its latest occupancy estimate."
        link="/live-parking" linkLabel="View live parking" />
      <EmptyCard title="CCTV cameras" subtitle="Camera management" icon={Cctv} emptyIcon={Video}
        message={cameraMessage} detail="Manage camera connections and video processing."
        link="/cctv-cameras" linkLabel="Manage CCTV cameras" />
    </div>
  </>
}
