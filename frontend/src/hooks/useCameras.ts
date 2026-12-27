import { useCallback } from 'react'
import { cameraApi } from '../services/cameraApi'
import { usePolling } from './usePolling'

export function useCameras() {
  const load = useCallback((signal: AbortSignal) => cameraApi.list(signal), [])
  return usePolling(load, 15000)
}
