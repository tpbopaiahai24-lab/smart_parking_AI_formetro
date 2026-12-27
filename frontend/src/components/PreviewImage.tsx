import { useEffect, useState } from 'react'
import { Video } from 'lucide-react'

export function PreviewImage({ blob }: { blob: Blob | null }) {
  const [url, setUrl] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    setFailed(false)
    if (!blob) { setUrl(null); return }
    const objectUrl = URL.createObjectURL(blob)
    setUrl(objectUrl)
    return () => URL.revokeObjectURL(objectUrl)
  }, [blob])
  return <div className="preview-frame">
    {url && !failed ? <img src={url} alt="Latest annotated camera frame" onError={() => setFailed(true)} />
      : <div className="preview-placeholder"><Video size={30} /><strong>{failed ? 'Preview could not be displayed' : 'No annotated preview available'}</strong>
        <span>Start processing a video or RTSP stream to see a frame.</span></div>}
  </div>
}
