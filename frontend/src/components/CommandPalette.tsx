import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { navigation } from './navigation'

export function CommandPalette({ onClose }: { onClose: () => void }) {
  const [query, setQuery] = useState('')
  const [index, setIndex] = useState(0)
  const navigate = useNavigate()
  const matches = navigation.filter(n => (n.label + ' ' + n.description).toLowerCase().includes(query.trim().toLowerCase()))
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    return () => previous?.focus()
  }, [])
  function go(path: string) { navigate(path); onClose() }
  function keys(e: React.KeyboardEvent) {
    if (e.key === 'Escape') onClose()
    if (e.key === 'ArrowDown') { e.preventDefault(); setIndex(i => Math.min(i + 1, matches.length - 1)) }
    if (e.key === 'ArrowUp') { e.preventDefault(); setIndex(i => Math.max(i - 1, 0)) }
    if (e.key === 'Enter' && matches[index]) { e.preventDefault(); go(matches[index].path) }
  }
  return <div className="palette-back" onClick={onClose}>
    <div className="palette" role="dialog" aria-modal="true" aria-label="Quick search" onClick={e => e.stopPropagation()} onKeyDown={keys}>
      <input autoFocus aria-label="Search pages" placeholder="Jump to a page…" value={query}
        onChange={e => { setQuery(e.target.value); setIndex(0) }} />
      <ul>{matches.map(({ label, path, icon: Icon }, i) => <li key={path}>
        <button aria-selected={i === index} onMouseEnter={() => setIndex(i)} onClick={() => go(path)}><Icon size={18} />{label}</button>
      </li>)}</ul>
    </div>
  </div>
}
