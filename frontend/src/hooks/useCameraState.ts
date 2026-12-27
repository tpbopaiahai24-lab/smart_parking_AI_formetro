import { useCallback } from 'react'
import { cameraApi } from '../services/cameraApi'
import { usePolling } from './usePolling'

export function useCameraState(id: number) {
  const load = useCallback(async (signal: AbortSignal) => {
    const [connection, processing] = await Promise.all([
      cameraApi.connection(id, signal), cameraApi.processing(id, signal),
    ])
    return { connection, processing }
  }, [id])
  return usePolling(load)
}

export function useMonitoring(id: number) {
  const load = useCallback(async (signal: AbortSignal) => {
    const [connection, processing, detections, estimate, preview] = await Promise.all([
      cameraApi.connection(id, signal), cameraApi.processing(id, signal),
      cameraApi.detections(id, signal), cameraApi.estimate(id, signal), cameraApi.preview(id, signal),
    ])
    return { connection, processing, detections, estimate, preview }
  }, [id])
  return usePolling(load, 4000)
}
