import { apiUrl } from './api'
import { cameraApi } from './cameraApi'
import type { Page, ParkingSlot } from '../types/camera'

export interface Vehicle { id: number; registration_number: string; vehicle_type: string }
export interface GateSession {
  id: number; vehicle_id: number; slot_id: number | null
  entry_time: string; exit_time: string | null; session_status: 'active' | 'closed'
}
export interface FacilityOccupancy { facility_id: number; name: string; address: string; available: number; occupied: number; unknown: number }
export type SlotStatus = ParkingSlot['status']

async function send<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(apiUrl('/api/v1/' + path), {
    method, signal, cache: 'no-store',
    ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}),
  })
  if (!response.ok) {
    const data = await response.json().catch(() => ({})) as { detail?: unknown }
    throw new Error(typeof data.detail === 'string' ? data.detail : `Request failed (${response.status}).`)
  }
  return response.json() as Promise<T>
}

async function all<T>(resource: string, signal?: AbortSignal) {
  const items: T[] = []
  while (true) {
    const page = await send<Page<T>>(`${resource}?limit=100&offset=${items.length}`, 'GET', undefined, signal)
    items.push(...page.items)
    if (!page.items.length || items.length >= page.total) return items
  }
}

export async function loadLayout(signal?: AbortSignal) {
  const [facilities, zones, slots] = await Promise.all([
    cameraApi.facilities(signal), cameraApi.zones(signal), cameraApi.slots(signal),
  ])
  return { facilities, zones, slots }
}

export const parkingApi = {
  occupancy: (signal?: AbortSignal) => send<FacilityOccupancy[]>('occupancy/by-facility', 'GET', undefined, signal),
  vehicles: (signal?: AbortSignal) => all<Vehicle>('vehicles', signal),
  sessions: (signal?: AbortSignal) => all<GateSession>('parking-sessions', signal),
  createVehicle: (registration_number: string, vehicle_type: string) =>
    send<Vehicle>('vehicles', 'POST', { registration_number, vehicle_type }),
  createZone: (facility_id: number, name: string, floor: string) =>
    send<{ id: number }>('zones', 'POST', { facility_id, name, floor }),
  createSlot: (zone_id: number, slot_code: string, vehicle_type: string) =>
    send<ParkingSlot>('slots', 'POST', { zone_id, slot_code, vehicle_type, status: 'unknown' }),
  setStatus: (id: number, status: SlotStatus) => send<ParkingSlot>(`slots/${id}/status`, 'PATCH', { status }),
  checkIn: (vehicle_id: number, slot_id: number | null) => send<GateSession>('parking-sessions', 'POST', { vehicle_id, slot_id }),
  checkOut: (id: number) => send<GateSession>(`parking-sessions/${id}/close`, 'POST', {}),
}
