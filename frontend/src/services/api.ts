import type { HealthResponse } from '../types/health'

const baseUrl = (import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')).replace(/\/$/, '')

export function apiUrl(path: string): string {
  return `${baseUrl}${path}`
}

export async function getHealth(signal: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${baseUrl}/api/health`, { signal })
  if (!response.ok) throw new Error('Health request failed')
  return response.json() as Promise<HealthResponse>
}
