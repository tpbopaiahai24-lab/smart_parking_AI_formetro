import { apiUrl } from './api'
export interface Trend {
  at: string
  available: number
  occupied: number
  uncertain: number
  percentage: number | null
  observations: number
}
export interface Snapshot extends Omit<Trend, 'observations'> { source: string }
export interface FacilityAnalytics {
  facility_id: number
  facility_name: string
  capacity: number | null
  source: string | null
  observation_count: number
  latest: Snapshot | null
  daily: Trend[]
  weekly: Trend[]
  peak: { hour_utc: number; percentage: number; observations: number; days: number } | null
  start: string
  end: string
}
export interface Prediction { horizon_minutes: number; at: string; percentage: number; available_estimate: number | null
  available_low_estimate: number | null; available_high_estimate: number | null; interval_method: string | null }
export interface WeatherContext { horizon_minutes: number; valid_at: string; temperature_c: number | null
  precipitation_mm: number | null; wind_speed_kmh: number | null; weather_code: number | null }
export interface Forecast {
  facility_id: number
  capacity: number | null
  source: string | null
  status: 'ready' | 'insufficient_data'
  methodology: string
  quality: { sufficient: boolean; samples: number; days: number; reasons: string[]; capacity_known: boolean }
  predictions: Prediction[]
  as_of: string
  history: Trend[]
  weather_context: WeatherContext[] | null
  weather_note: string | null
}
export interface Evaluation {
  facility_id: number
  split: string
  minimum_pairs: number
  horizons: { horizon_minutes: number; samples: number; status: string
    method?: string | null
    selected?: { mae: number; rmse: number } | null
    moving_average: { mae: number; rmse: number } | null
    persistence: { mae: number; rmse: number } | null }[]
}
async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(apiUrl('/api/v1' + path), { signal, cache: 'no-store' })
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: string }
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Analytics unavailable.')
  }
  return response.json() as Promise<T>
}
export interface Heatmap { facility_id: number; timezone: string; observations: number; cells: (number | null)[][] }
export const localZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
export const analyticsApi = {
  heatmap: (id: number, start: string, end: string, signal?: AbortSignal) => get<Heatmap>('/analytics/facilities/' + id +
    '/heatmap?start=' + encodeURIComponent(start) + '&end=' + encodeURIComponent(end) + '&timezone=' + encodeURIComponent(localZone()), signal),
  overview: (start: string, end: string, signal?: AbortSignal) =>
    get<{ facilities: FacilityAnalytics[] }>('/analytics/overview?start=' + encodeURIComponent(start) +
      '&end=' + encodeURIComponent(end), signal),
  history: (id: number, start: string, end: string, period: string, signal?: AbortSignal) =>
    get<{ points: Trend[] }>('/analytics/facilities/' + id + '/history?start=' + encodeURIComponent(start) +
      '&end=' + encodeURIComponent(end) + '&period=' + period, signal),
  forecast: (id: number, signal?: AbortSignal, floor?: string) => get<Forecast>('/predictions/facilities/' + id +
    (floor ? '?floor=' + encodeURIComponent(floor) : ''), signal),
  evaluation: (id: number, signal?: AbortSignal, floor?: string) => get<Evaluation>('/predictions/facilities/' + id +
    '/evaluation' + (floor ? '?floor=' + encodeURIComponent(floor) : ''), signal),
}
export const percent = (n: number | null | undefined) => n == null ? '—' : n.toFixed(1) + '%'
