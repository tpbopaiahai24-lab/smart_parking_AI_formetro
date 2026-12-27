import { apiUrl } from './api'
import type { Prediction } from './analyticsApi'

export interface Preferences {
  vehicle_type?: string
  preferred_facility_id?: number
  accessibility_required: boolean
  parking_category?: string
}
export interface Recommendation {
  facility_id: number
  name: string
  address: string
  description: string | null
  access_type: 'unknown' | 'public' | 'permit_required' | 'private'
  accessible: boolean | null
  parking_category: string | null
  capacity: number | null
  availability: 'confirmed' | 'estimated' | 'unknown'
  recommended: boolean
  confirmed_available: number | null
  compatible_available: number | null
  confirmed_occupied: number | null
  estimated_available: number | null
  estimated_occupied: number | null
  uncertain: number | null
  unknown_spaces: number | null
  occupancy_percentage: number | null
  last_updated: string | null
  reasons: string[]
  forecasts: Prediction[]
  forecast_note: string | null
  estimated_arrival_minutes: number | null
  arrival_available_estimate: number | null
  arrival_horizon_minutes: number | null
  arrival_note: string | null
}
export interface RecommendationResponse {
  items: Recommendation[]
  freshness_minutes: number
  ranking: string
}
export interface BatchAllocation { facility_id: number; assignments: { vehicle_id: number; slot_id: number; slot_code: string; floor: string }[] }
export async function allocateBatch(facilityId: number, vehicleIds: number[], signal?: AbortSignal) {
  const response = await fetch(apiUrl('/api/v1/recommendations/allocate'), { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ facility_id: facilityId, vehicle_ids: vehicleIds }),
    signal, cache: 'no-store' })
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: string }
    throw new Error(body.detail || 'Bay allocation failed.')
  }
  return response.json() as Promise<BatchAllocation>
}
export async function evaluateRecommendations(preferences: Preferences, signal?: AbortSignal,
  destination?: { latitude: number; longitude: number }) {
  const response = await fetch(apiUrl('/api/v1/recommendations/' + (destination ? 'arrivals' : 'evaluate')), {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(destination ? { ...preferences, destination_latitude: destination.latitude,
      destination_longitude: destination.longitude } : preferences), signal, cache: 'no-store',
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: string }
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Recommendations are unavailable.')
  }
  return response.json() as Promise<RecommendationResponse>
}
