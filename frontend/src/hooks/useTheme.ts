import { useEffect, useState } from 'react'

export type Theme = 'light' | 'dark'

function initial(): Theme {
  try {
    const saved = localStorage.getItem('smartpark-theme')
    if (saved === 'light' || saved === 'dark') return saved
  } catch { /* Storage may be blocked. */ }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(initial)
  useEffect(() => { document.documentElement.dataset.theme = theme }, [theme])
  function toggle() {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    try { localStorage.setItem('smartpark-theme', next) } catch { /* Keep it for this visit only. */ }
  }
  return { theme, toggle }
}
