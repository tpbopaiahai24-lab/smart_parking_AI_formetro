export type CameraStatus = 'offline' | 'online' | 'error'
export type ProcessingState = 'idle' | 'starting' | 'running' | 'stopping' | 'stopped' | 'completed' | 'error'

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface Camera {
  id: number
  facility_id: number
  name: string
  camera_type: string
  stream_url: string | null
  parking_capacity: number | null
  status: CameraStatus
  created_at: string
}

export interface Facility {
  id: number
  name: string
  address: string
  description: string | null
  created_at: string
  latitude?: number | null
  longitude?: number | null
}

export interface ParkingZone {
  id: number
  facility_id: number
  name: string
  floor: string
  description: string | null
}

export interface ParkingSlot {
  id: number
  zone_id: number
  slot_code: string
  vehicle_type: string
  status: 'available' | 'occupied' | 'unknown'
  created_at: string
}

export interface ConnectionStatus {
  camera_id: number
  stored_status: CameraStatus
  camera_connected: boolean | null
}

export interface ProcessingStatus {
  camera_id: number
  run_id: string | null
  source_kind: 'upload' | 'rtsp' | null
  status: ProcessingState
  camera_connected: boolean | null
  error: string | null
  video_time_seconds: number | null
}

export interface VehicleDetection {
  track_id: number | null
  vehicle_class: string
  confidence: number
  box: [number, number, number, number]
  parked: boolean
}

export interface DetectionSnapshot {
  run_id: string
  video_time_seconds: number
  detections: VehicleDetection[]
}

export interface EstimateSnapshot {
  camera_id: number
  run_id: string
  source_kind: 'upload' | 'rtsp'
  capacity: number
  parked_count: number
  raw_parked_count: number
  available_estimate: number
  video_time_seconds: number
  observed_at: string
}

export interface CameraCreate {
  facility_id: number
  name: string
  camera_type: string
  parking_capacity: number | null
  stream_url: string | null
}
