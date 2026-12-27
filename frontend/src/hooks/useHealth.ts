import { useEffect, useState } from 'react'
import { getHealth } from '../services/api'

export type ConnectionStatus = 'checking' | 'online' | 'offline'

export function useHealth(): ConnectionStatus {
  const [status, setStatus] = useState<ConnectionStatus>('checking')
  useEffect(() => {
    let disposed = false
    let timer: ReturnType<typeof setTimeout> | undefined
    let controller: AbortController | undefined
    let timeout: ReturnType<typeof setTimeout> | undefined
    async function check() {
      controller = new AbortController()
      timeout = setTimeout(() => controller?.abort(), 5000)
      try {
        await getHealth(controller.signal)
        if (!disposed) setStatus('online')
      } catch {
        if (!disposed) setStatus('offline')
      } finally {
        clearTimeout(timeout)
        if (!disposed) timer = setTimeout(check, 15000)
      }
    }
    void check()
    return () => {
      disposed = true
      controller?.abort()
      clearTimeout(timer)
      clearTimeout(timeout)
    }
  }, [])
  return status
}
