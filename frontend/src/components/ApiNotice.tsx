import { AlertCircle, LoaderCircle, RefreshCw } from 'lucide-react'
import { errorMessage } from '../services/cameraApi'

export function ApiNotice({ error, loading, retry }: { error?: unknown; loading?: boolean; retry?: () => void }) {
  if (loading) return <div className="notice neutral" role="status"><LoaderCircle size={17} className="spin" /> Loading…</div>
  if (!error) return null
  return <div className="notice error" role="alert"><AlertCircle size={18} /><span>{errorMessage(error)}</span>
    {retry && <button className="text-button" onClick={retry}><RefreshCw size={15} /> Retry</button>}
  </div>
}
