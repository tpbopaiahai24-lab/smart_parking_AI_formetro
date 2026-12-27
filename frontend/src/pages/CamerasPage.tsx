import { useState } from 'react'
import { Building2, Cctv, Plus } from 'lucide-react'
import { useCameras } from '../hooks/useCameras'
import { ApiNotice } from '../components/ApiNotice'
import { CameraCard } from '../components/CameraCard'
import { RegisterCamera } from '../components/RegisterCamera'
import { RegisterFacility } from '../components/RegisterFacility'
import { PlateReaderPanel } from '../components/PlateReaderPanel'

export function CamerasPage() {
  const cameras = useCameras()
  const [registering, setRegistering] = useState(false)
  const [registeringFacility, setRegisteringFacility] = useState(false)
  const [created, setCreated] = useState(false)
  return <>
    <div className="page-heading heading-row">
      <div><div className="eyebrow section-eyebrow">CAMERA OPERATIONS</div><h1>CCTV cameras</h1>
        <p>Manage registered cameras and video processing runs.</p></div>
      <button className="primary-button" onClick={() => setRegistering(!registering)}><Plus size={17} /> Register camera</button>
      <button className="secondary-button" onClick={() => setRegisteringFacility(!registeringFacility)}><Building2 size={17} /> Register facility</button>
    </div>
    {created && <div className="notice success" role="status">Camera registered successfully.</div>}
    {registering && <RegisterCamera onCancel={() => setRegistering(false)} onCreated={() => {
      setRegistering(false); setCreated(true); cameras.refresh()
    }} />}
    {registeringFacility && <RegisterFacility onCancel={() => setRegisteringFacility(false)} onCreated={() => {
      setRegisteringFacility(false); cameras.refresh()
    }} />}
    <ApiNotice loading={cameras.loading} error={cameras.error} retry={cameras.refresh} />
    {!cameras.error && !cameras.loading && cameras.data?.length === 0 &&
      <section className="panel workspace-empty"><div className="empty-icon"><Cctv size={27} /></div>
        <h2>No registered cameras</h2><p className="help-text">Register a camera to process an upload or connect an RTSP source.</p></section>}
    <div className="camera-grid">
      {cameras.data?.map(camera => <CameraCard key={camera.id} camera={camera} onChange={cameras.refresh} />)}
    </div>
    <PlateReaderPanel />
  </>
}
