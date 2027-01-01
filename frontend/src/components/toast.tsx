import { useCallback, useRef, useState } from 'react'

type Toast = { id: number; text: string; error: boolean }

export function useToasts() {
  const [items, setItems] = useState<Toast[]>([])
  const next = useRef(0)
  const push = useCallback((text: string, error = false) => {
    const id = ++next.current
    setItems(old => [...old, { id, text, error }])
    setTimeout(() => setItems(old => old.filter(t => t.id !== id)), error ? 7000 : 3500)
  }, [])
  const view = <div className="toasts" aria-live="polite">
    {items.map(t => <div key={t.id} className={'toast' + (t.error ? ' error' : '')}>{t.text}</div>)}
  </div>
  return [push, view] as const
}
