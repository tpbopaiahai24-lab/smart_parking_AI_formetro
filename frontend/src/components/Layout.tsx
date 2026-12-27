import { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { Menu, ParkingSquare, X, Radio } from 'lucide-react'
import { navigation } from './navigation'
import { useHealth } from '../hooks/useHealth'

export function Layout() {
  const [menuOpen, setMenuOpen] = useState(false)
  const status = useHealth()
  const statusText = status === 'online' ? 'API online' : status === 'checking' ? 'Checking API' : 'API offline'
  return (
    <div className="app-shell flex min-h-screen">
      {menuOpen && <button className="backdrop" aria-label="Close navigation" onClick={() => setMenuOpen(false)} />}
      <aside className={`sidebar ${menuOpen ? 'sidebar-open' : ''}`}>
        <div className="brand">
          <div className="brand-icon"><ParkingSquare size={27} strokeWidth={2.2} /></div>
          <div><div className="brand-name">SmartPark <span>AI</span></div><div className="brand-caption">PARKING OPERATIONS</div></div>
          <button className="close-menu" aria-label="Close navigation" onClick={() => setMenuOpen(false)}><X size={20} /></button>
        </div>
        <div className="nav-caption">WORKSPACE</div>
        <nav aria-label="Main navigation" className="side-nav">
          {navigation.map(({ label, path, icon: Icon }) => (
            <NavLink key={path} to={path} end={path === '/'} onClick={() => setMenuOpen(false)}
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              <Icon size={20} strokeWidth={1.8} /><span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer"><div className="footer-icon"><Radio size={19} /></div><div><strong>System workspace</strong><small>Camera operations</small></div></div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="top-title"><button className="menu-button" aria-label="Open navigation" onClick={() => setMenuOpen(true)}><Menu size={22} /></button><span>SmartPark AI</span><span className="top-divider" /><span className="top-context">Operations console</span></div>
          <div className={`status-pill ${status}`} role="status"><span className="status-dot" />{statusText}</div>
        </header>
        <main className="content"><Outlet /></main>
      </div>
    </div>
  )
}
