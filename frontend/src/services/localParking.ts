import { apiUrl } from './api'

export interface ParkingLocation {
  id: number
  facility_id: number
  zone_id: number | null
  slot_id: number | null
  nickname: string | null
  notes: string | null
  started_at: string
  ended_at: string | null
  status: 'active' | 'completed'
  created_at: string
  updated_at: string
}
export type NewLocation = Pick<ParkingLocation, 'facility_id' | 'zone_id' | 'slot_id' | 'nickname' | 'notes' | 'started_at'>
const base = '/api/v1/my-parking/sessions'

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response
  try { response = await fetch(apiUrl(path), { cache: 'no-store', ...options }) }
  catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e
    throw new Error('Cannot reach the My Parking API.')
  }
  if (!response.ok) {
    let detail = ''
    try {
      const body = await response.json() as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
    } catch { /* Non-JSON response. */ }
    throw new Error(detail || 'My Parking request failed (' + response.status + ').')
  }
  if (response.status === 204) return undefined as T
  return await response.json() as T
}
const json = (body: unknown): RequestInit => ({ headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export async function loadLocations(signal?: AbortSignal): Promise<ParkingLocation[]> {
  const items: ParkingLocation[] = []
  while (true) {
    const page = await request<{ items: ParkingLocation[]; total: number }>(base + '?limit=100&offset=' + items.length, { signal })
    items.push(...page.items)
    if (!page.items.length || items.length >= page.total) return items
  }
}
export const currentLocations = (signal?: AbortSignal) => request<ParkingLocation[]>(base + '/current', { signal })
export const createLocation = (input: NewLocation) => request<ParkingLocation>(base, { method: 'POST', ...json(input) })
export const completeLocation = (id: number) => request<ParkingLocation>(base + '/' + id + '/complete', { method: 'PATCH', ...json({}) })
export const deleteLocation = (id: number) => request<void>(base + '/' + id, { method: 'DELETE' })

export function filterLocations(items: ParkingLocation[], facility: string, search: string,
                                startDate: string, endDate: string): ParkingLocation[] {
  const query = search.trim().toLocaleLowerCase()
  return items.filter(r => {
    const localDay = localDate(new Date(r.started_at))
    return (!facility || String(r.facility_id) === facility) &&
      (!query || (r.nickname ?? '').toLocaleLowerCase().includes(query)) &&
      (!startDate || localDay >= startDate) && (!endDate || localDay <= endDate)
  }).sort((a, b) => Date.parse(b.started_at) - Date.parse(a.started_at))
}
export function localDate(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate())
}
export function localDateTime(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return localDate(date) + 'T' + pad(date.getHours()) + ':' + pad(date.getMinutes())
}
