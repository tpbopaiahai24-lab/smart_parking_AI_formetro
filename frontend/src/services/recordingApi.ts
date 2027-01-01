import { apiUrl } from './api'
import type { Page } from '../types/camera'
import type { Point } from './bayGeometry'

export interface Bay { label: string; polygon: Point[] }
export interface BayLayout { id: number; facility_id: number; camera_id: number | null; name: string; bays: Bay[] }
export interface Vehicle { box: [number, number, number, number]; label: string; confidence: number }
export interface Timeline {
  points: { seconds: number; available: number; occupied: number; uncertain: number; vehicles: number | null }[]
  events: { seconds: number; bay: string; status: 'available' | 'occupied' }[]
  event_count: number
}
export interface MapUpdate { updated: number; uncertain: number; unmatched: string[] }

export interface Recording {
  id: string
  facility_id: number
  camera_id: number | null
  filename: string
  size_bytes: number
  fps: number
  frame_count: number
  width: number
  height: number
  status: 'uploaded' | 'queued' | 'running' | 'completed' | 'error'
  error: string | null
  sampled_frames: number
  total_spaces: number | null
  available: number | null
  occupied: number | null
  uncertain: number | null
  occupancy_percentage: number | null
  media_kind?: 'photo' | 'video'
  vehicle_count?: number | null
  bay_count?: number
  created_at: string
  capture_started_at: string | null
}
export interface Space {
  space_id: string
  polygon: [number, number][]
  status: 'available' | 'occupied' | 'uncertain'
  detection_confidence: number
  occupancy_confidence: number | null
}
export interface Frame {
  frame_number: number
  video_time_seconds: number
  spaces: Space[]
  vehicles?: Vehicle[] | null
}
const base = '/api/v1/recordings'
async function call<T>(path: string, method = 'GET', body?: unknown, root = base): Promise<T> {
  const res = await fetch(apiUrl(root + path), { method, cache: 'no-store',
    ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}) })
  if (!res.ok) {
    const body = await res.json().catch(() => ({})) as { detail?: string }
    throw new Error(typeof body.detail === 'string' ? body.detail : res.status === 422
      ? 'A bay outline is not valid. Check for crossed or very small outlines and repeated labels.' : 'Recording request failed.')
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}
export const recordingApi = {
  list: async (): Promise<Recording[]> => {
    const rows: Recording[] = []
    while (true) {
      const page = await call<Page<Recording>>('?limit=100&offset=' + rows.length)
      rows.push(...page.items)
      if (!page.items.length || rows.length >= page.total) return rows
    }
  },
  detail: (id: string) => call<Recording>('/' + id),
  start: (id: string, consent = false) => fetch(apiUrl(base + '/' + id + '/start'), {
    method: 'POST', headers: consent ? { 'X-Privacy-Consent': 'true' } : {}, cache: 'no-store',
  }).then(async res => { if (!res.ok) { const body = await res.json().catch(() => ({})) as { detail?: string }; throw new Error(body.detail || 'Could not start recording.') }; return res.json() as Promise<Recording> }),
  remove: (id: string) => call<void>('/' + id, 'DELETE'),
  frames: (id: string, offset = 0) => call<Page<Frame>>('/' + id + '/frames?limit=100&offset=' + offset),
  image: (id: string, number: number) => apiUrl(base + '/' + id + '/frames/' + number + '/image'),
  poster: (id: string) => apiUrl(base + '/' + id + '/poster'),
  resultsCsv: (id: string) => apiUrl(base + '/' + id + '/results.csv'),
  timeline: (id: string) => call<Timeline>('/' + id + '/timeline'),
  bays: (id: string) => call<{ bays: Bay[] }>('/' + id + '/bays').then(r => r.bays),
  saveBays: (id: string, bays: Bay[]) => call<Recording>('/' + id + '/bays', 'PUT', { bays }),
  findVehicles: (id: string) => call<{ vehicles: Vehicle[] }>('/' + id + '/find-vehicles', 'POST').then(r => r.vehicles),
  applyToMap: (id: string) => call<MapUpdate>('/' + id + '/apply-to-map', 'POST'),
  layouts: (facility: number) => call<BayLayout[]>('?facility_id=' + facility, 'GET', undefined, '/api/v1/bay-layouts'),
  saveLayout: (body: Omit<BayLayout, 'id'>) => call<BayLayout>('', 'POST', body, '/api/v1/bay-layouts'),
  source: (id: string) => apiUrl(base + '/' + id + '/source'),
  captureTime: async (id: string, capture_started_at: string, camera_id?: number): Promise<Recording> => {
    const res = await fetch(apiUrl(base + '/' + id + '/capture-time'), {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ capture_started_at, camera_id }),
    })
    if (!res.ok) throw new Error('Could not save capture time.')
    return res.json() as Promise<Recording>
  },
  upload: (file: File, facility: number, progress: (percent: number) => void, captureTime?: string, cameraId?: number, consent = false): Promise<Recording> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', apiUrl(base + '?facility_id=' + facility + '&filename=' + encodeURIComponent(file.name) +
        (captureTime ? '&capture_started_at=' + encodeURIComponent(captureTime) : '') +
        (cameraId ? '&camera_id=' + cameraId : '')))
      xhr.setRequestHeader('Content-Type', /^(video|image)\//.test(file.type) ? file.type : 'application/octet-stream')
      if (consent) xhr.setRequestHeader('X-Privacy-Consent', 'true')
      xhr.upload.onprogress = e => { if (e.lengthComputable) progress(Math.round(e.loaded / e.total * 100)) }
      xhr.onerror = () => reject(new Error('Cannot reach the SmartPark API.'))
      xhr.onload = () => {
        try {
          const body = JSON.parse(xhr.responseText) as Recording & { detail?: string }
          if (xhr.status < 200 || xhr.status >= 300) reject(new Error(body.detail || 'Upload failed.'))
          else resolve(body)
        } catch { reject(new Error('Invalid upload response.')) }
      }
      xhr.send(file)
    }),
}
