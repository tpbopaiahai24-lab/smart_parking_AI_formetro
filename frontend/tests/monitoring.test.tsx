import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import App from '../src/App'

const camera = { id: 7, facility_id: 2, name: 'Test camera', camera_type: 'fixed',
  stream_url: 'rtsp://example.invalid/live', parking_capacity: 12, status: 'offline', created_at: '2025-01-01T00:00:00Z' }
const estimate = { camera_id: 7, run_id: 'test-run', source_kind: 'upload', capacity: 12,
  parked_count: 4, raw_parked_count: 4, available_estimate: 8, video_time_seconds: 3,
  observed_at: '2025-01-01T00:00:00Z' }

function backend() {
  let status = 'idle'
  let available = false
  const calls: Array<{ path: string; options?: RequestInit }> = []
  const response = (body: unknown, code = 200) => new Response(JSON.stringify(body), {
    status: code, headers: { 'Content-Type': 'application/json' },
  })
  const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
    const path = new URL(url).pathname
    calls.push({ path, options })
    if (path === '/api/health') return response({ status: 'healthy', service: 'SmartPark AI' })
    if (path === '/api/v1/cameras') return response({ items: [camera], total: 1, limit: 100, offset: 0 })
    if (path.endsWith('/connection')) return response({ camera_id: 7, stored_status: 'offline', camera_connected: false })
    if (path.endsWith('/processing/upload') || path.endsWith('/processing/rtsp')) {
      status = 'running'; available = true
      return response({ camera_id: 7, run_id: 'test-run', source_kind: 'upload', status, camera_connected: null, error: null, video_time_seconds: 3 }, 202)
    }
    if (path.endsWith('/processing/stop')) { status = 'stopped'; return response({ status }) }
    if (path.endsWith('/processing')) return response({ camera_id: 7, run_id: available ? 'test-run' : null,
      source_kind: available ? 'upload' : null, status, camera_connected: null, error: null, video_time_seconds: available ? 3 : null })
    if (path.endsWith('/capacity')) return response({ camera_id: 7, parking_capacity: 15 })
    if (path.endsWith('/detections/latest')) return available
      ? response({ run_id: 'test-run', video_time_seconds: 3, detections: [{ track_id: 1 }, { track_id: 2 }] }) : response({ detail: 'No frame' }, 404)
    if (path.endsWith('/occupancy/latest')) return available ? response(estimate) : response({ detail: 'No estimate' }, 404)
    if (path.endsWith('/preview')) return available ? new Response(new Blob(['jpeg'], { type: 'image/jpeg' })) : response({ detail: 'No preview' }, 404)
    return response({ detail: 'Not found' }, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL = vi.fn(() => 'blob:test-preview')
    static revokeObjectURL = vi.fn()
  })
  return { calls, fetchMock, setAvailable: () => { available = true } }
}

function page(path: string) {
  return render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
}

describe('camera integration', () => {
  it('uploads raw video, starts RTSP, stops processing and saves capacity', async () => {
    const api = backend()
    page('/cctv-cameras')
    await screen.findByRole('heading', { name: 'Test camera' })
    fireEvent.click(screen.getByRole('checkbox', { name: /authorized to process/i }))
    await waitFor(() => expect(screen.getByRole('button', { name: /start rtsp/i })).toBeEnabled())
    fireEvent.change(screen.getByLabelText(/parking capacity/i), { target: { value: '15' } })
    fireEvent.click(screen.getByRole('button', { name: /save capacity/i }))
    await screen.findByText('Capacity updated.')
    const capacity = api.calls.find(c => c.path.endsWith('/capacity'))
    expect(capacity?.options?.method).toBe('PATCH')
    expect(capacity?.options?.body).toBe(JSON.stringify({ parking_capacity: 15 }))
    const file = new File(['video bytes'], 'parking.mp4', { type: 'video/mp4' })
    fireEvent.change(screen.getByLabelText(/recorded video/i), { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: /upload & start/i }))
    await screen.findByText('Video processing started.')
    const upload = api.calls.find(c => c.path.endsWith('/processing/upload'))
    expect(upload?.options?.body).toBe(file)
    expect(upload?.options?.headers).toEqual({ 'Content-Type': 'video/mp4', 'X-Privacy-Consent': 'true' })
    await waitFor(() => expect(screen.getByRole('button', { name: /^stop$/i })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: /^stop$/i }))
    await screen.findByText('Stop requested.')
    await waitFor(() => expect(screen.getByRole('button', { name: /start rtsp/i })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: /start rtsp/i }))
    await screen.findByText('RTSP processing requested.')
    expect(api.calls.some(c => c.path.endsWith('/processing/rtsp') && c.options?.method === 'POST')).toBe(true)
  })

  it('refreshes monitoring and displays real response preview and estimates', async () => {
    const api = backend()
    page('/live-parking?camera=7')
    await screen.findByText('No annotated preview available')
    expect(screen.getByText('No estimate timestamp available')).toBeInTheDocument()
    await waitFor(() => expect(api.calls.some(c => c.path.endsWith('/preview'))).toBe(true))
    api.setAvailable()
    await screen.findByAltText('Latest annotated camera frame', {}, { timeout: 7000 })
    expect(screen.getByText(/Estimate updated/)).toBeInTheDocument()
    expect(screen.getByText('8', { selector: 'strong' })).toBeInTheDocument()
    expect(api.calls.filter(c => c.path.endsWith('/preview')).length).toBeGreaterThan(1)
    expect(api.calls.filter(c => c.path.endsWith('/processing')).length).toBeGreaterThan(1)
  }, 10000)

  it('shows the overview and reports connection failures', async () => {
    backend()
    const view = page('/')
    await screen.findByText('1 registered camera')
    view.unmount()
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')))
    page('/cctv-cameras')
    await screen.findByText(/Cannot reach the SmartPark API/)
  })
})
