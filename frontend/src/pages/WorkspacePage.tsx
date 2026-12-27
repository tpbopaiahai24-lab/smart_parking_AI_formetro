import { Link, useLocation } from 'react-router-dom'
import { ArrowLeft, Clock3 } from 'lucide-react'
import { navigation } from '../components/navigation'
const emptyMessages: Record<string, string> = {
  '/live-parking': 'Waiting for live parking data',
  '/cctv-cameras': 'No CCTV cameras connected',
  '/analytics': 'No parking data available for analytics',
  '/demand-prediction': 'No demand predictions available',
  '/find-my-vehicle': 'Vehicle localization is not available yet',
}
export function WorkspacePage() {
  const { pathname } = useLocation()
  const item = navigation.find((entry) => entry.path === pathname)
  if (!item) return <div className="panel"><h1>Page not found</h1><Link className="panel-link" to="/">Return to overview</Link></div>
  const Icon = item.icon
  return (
    <>
      <Link className="back-link" to="/"><ArrowLeft size={16} /> Overview</Link>
      <div className="page-heading"><div className="panel-icon"><Icon size={23} /></div><h1>{item.label}</h1><p>{item.description}</p></div>
      <section className="panel workspace-empty">
        <div className="empty-icon"><Clock3 size={27} /></div>
        <h2>{emptyMessages[pathname]}</h2><p>This feature will be available in a future phase.</p>
      </section>
    </>
  )
}
