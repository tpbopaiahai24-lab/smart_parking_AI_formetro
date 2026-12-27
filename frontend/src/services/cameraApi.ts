import type {
  Camera, CameraCreate, ConnectionStatus, DetectionSnapshot, EstimateSnapshot,
  Facility, Page, ProcessingStatus, ParkingZone, ParkingSlot,
} from '../types/camera'
import { apiUrl } from './api'

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

async function request(path: string, options: RequestInit = {}): Promise<Response> {
  let response: Response
  try {
    response = await fetch(apiUrl(path), { cache: 'no-store', ...options })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'Cannot reach the SmartPark API. Check the backend connection.')
  }
  if (!response.ok) {
    let detail = ''
    try {
      const body = await response.json() as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
    } catch { /* The server may return a non-JSON error. */ }
    throw new ApiError(response.status, detail || `API request failed (${response.status}).`)
  }
  return response
}

async function json<T>(path: string, options?: RequestInit): Promise<T> {
  return (await request(path, options)).json() as Promise<T>
}

async function optional<T>(path: string, signal?: AbortSignal): Promise<T | null> {
  try { return await json<T>(path, { signal }) }
  catch (error) {
    if (error instanceof ApiError && error.status === 404) return null
    throw error
  }
}

async function listAll<T>(resource: string, signal?: AbortSignal): Promise<T[]> {
  const items: T[] = []
  const limit = 100
  while (true) {
    const page = await json<Page<T>>(`/api/v1/${resource}?limit=${limit}&offset=${items.length}`, { signal })
    items.push(...page.items)
    if (!page.items.length || items.length >= page.total) return items
  }
}

const cameraPath = (id: number) => `/api/v1/cameras/${id}`
const jsonBody = (body: unknown): RequestInit => ({
  headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
})

export const cameraApi = {
  list: (signal?: AbortSignal) => listAll<Camera>('cameras', signal),
  facilities: (signal?: AbortSignal) => listAll<Facility>('facilities', signal),
  zones: (signal?: AbortSignal) => listAll<ParkingZone>('zones', signal),
  slots: (signal?: AbortSignal) => listAll<ParkingSlot>('slots', signal),
  createFacility: (name: string, address: string, latitude?: number, longitude?: number) => json<Facility>('/api/v1/facilities', {
    method: 'POST', ...jsonBody({ name, address, latitude: latitude ?? null, longitude: longitude ?? null }),
  }),
  create: (body: CameraCreate) => json<Camera>('/api/v1/cameras', { method: 'POST', ...jsonBody(body) }),
  connection: (id: number, signal?: AbortSignal) => json<ConnectionStatus>(`${cameraPath(id)}/connection`, { signal }),
  processing: (id: number, signal?: AbortSignal) => json<ProcessingStatus>(`${cameraPath(id)}/processing`, { signal }),
  upload: (id: number, file: File) => json<ProcessingStatus>(
    `${cameraPath(id)}/processing/upload?filename=${encodeURIComponent(file.name)}`,
    { method: 'POST', headers: { 'Content-Type': file.type.startsWith('video/') ? file.type : 'application/octet-stream', 'X-Privacy-Consent': 'true' }, body: file },
  ),
  rtsp: (id: number) => json<ProcessingStatus>(`${cameraPath(id)}/processing/rtsp`, { method: 'POST', headers: { 'X-Privacy-Consent': 'true' } }),
  stop: (id: number) => json<ProcessingStatus>(`${cameraPath(id)}/processing/stop`, { method: 'POST' }),
  capacity: (id: number, parking_capacity: number) => json<{ camera_id: number; parking_capacity: number }>(
    `${cameraPath(id)}/capacity`, { method: 'PATCH', ...jsonBody({ parking_capacity }) },
  ),
  detections: (id: number, signal?: AbortSignal) => optional<DetectionSnapshot>(`${cameraPath(id)}/detections/latest`, signal),
  estimate: (id: number, signal?: AbortSignal) => optional<EstimateSnapshot>(`${cameraPath(id)}/occupancy/latest`, signal),
  preview: async (id: number, signal?: AbortSignal): Promise<Blob | null> => {
    try { return await (await request(`${cameraPath(id)}/preview`, { signal })).blob() }
    catch (error) {
      if (error instanceof ApiError && error.status === 404) return null
      throw error
    }
  },
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'An unexpected error occurred.'
}

export function isActive(status?: ProcessingStatus['status']) {
  return status === 'starting' || status === 'running' || status === 'stopping'
}
