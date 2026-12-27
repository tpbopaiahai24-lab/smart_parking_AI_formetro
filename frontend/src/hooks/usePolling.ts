import { useCallback, useEffect, useRef, useState } from 'react'

export function usePolling<T>(load: (signal: AbortSignal) => Promise<T>, interval = 5000) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [loading, setLoading] = useState(true)
  const [revision, setRevision] = useState(0)
  const previousLoad = useRef(load)
  const refresh = useCallback(() => setRevision((n) => n + 1), [])

  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    if (previousLoad.current !== load) {
      previousLoad.current = load
      setData(null)
      setLoading(true)
    }
    async function poll() {
      try {
        const result = await load(controller.signal)
        if (!controller.signal.aborted) {
          setData(result)
          setError(null)
          setLoading(false)
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err)
          setLoading(false)
        }
      } finally {
        if (!controller.signal.aborted && interval > 0) timer = setTimeout(poll, interval)
      }
    }
    void poll()
    return () => {
      controller.abort()
      if (timer) clearTimeout(timer)
    }
  }, [load, interval, revision])

  return { data, error, loading, refresh }
}
