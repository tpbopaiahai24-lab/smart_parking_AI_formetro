import { Link } from 'react-router-dom'
import { Grid3x3, TicketCheck } from 'lucide-react'

export function Hero() {
  return (
    <section className="hero">
      <div className="hero-copy">
        <div className="eyebrow hero-eyebrow"><span /> OPERATIONS DASHBOARD</div>
        <h1>Welcome to SmartPark AI</h1>
        <p>Your central workspace for smart parking availability, camera monitoring, demand insights and vehicle localization.</p>
        <div className="hero-actions">
          <Link to="/parking-map"><Grid3x3 size={16} /> Open parking map</Link>
          <Link to="/gate"><TicketCheck size={16} /> Check in a vehicle</Link>
        </div>
      </div>
      <svg className="hero-art" viewBox="0 0 330 200" fill="none" aria-hidden="true">
        <g stroke="#c7d2fe" strokeWidth="1.2" opacity=".55">
          <path d="M12 150 157 80 318 144 173 195Z M42 137 202 184 M72 122 233 171 M105 105 265 158 M55 168 200 97 M94 182 240 113 M134 193 279 129" />
          <path d="M81 123V65l83-40 91 37v57l-83 42-91-38Z M81 65l91 37 83-40 M172 102v59 M92 72v48l68 29v-48Z M183 107v42l61-32V76Z" />
          <path d="M101 79v40 M112 84v40 M124 89v41 M136 94v41 M148 99v41 M195 104v39 M208 98v38 M220 91v39 M232 85v38" />
          <path d="m81 65 83-40 91 37-83 40Z M99 64l65-31 72 29-65 32Z" />
          <circle cx="280" cy="48" r="15" /><path d="M280 41v14m-7-7h14 M39 72h12m-6-6v12" />
        </g>
      </svg>
    </section>
  )
}
