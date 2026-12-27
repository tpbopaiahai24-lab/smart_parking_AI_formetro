import type { LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'
interface EmptyCardProps {
  title: string
  subtitle: string
  icon: LucideIcon
  emptyIcon: LucideIcon
  message: string
  detail: string
  link: string
  linkLabel: string
}
export function EmptyCard({ title, subtitle, icon: Icon, emptyIcon: EmptyIcon, message, detail, link, linkLabel }: EmptyCardProps) {
  return (
    <section className="panel">
      <div className="panel-heading"><div className="panel-icon"><Icon size={21} /></div><div><h2>{title}</h2><p>{subtitle}</p></div></div>
      <div className="empty-area">
        <div className="empty-icon"><EmptyIcon size={27} strokeWidth={1.6} /></div>
        <h3>{message}</h3><p>{detail}</p>
      </div>
      <Link className="panel-link" to={link}>{linkLabel} <span aria-hidden="true">→</span></Link>
    </section>
  )
}
