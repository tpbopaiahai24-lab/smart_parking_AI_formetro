import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import App from '../src/App'

describe('recorded video dashboard', () => {
  it('shows counts for the selected frame, not the latest-frame recording summary', async () => {
    const recording = { id: 'test-id', facility_id: 1, camera_id: null, filename: 'test.mp4',
      status: 'uploaded', sampled_frames: 0, total_spaces: null, available: null, occupied: null,
      uncertain: null, occupancy_percentage: null, error: null }
    let started = false
    const response = (body: unknown) => new Response(JSON.stringify(body), {
      headers: { 'Content-Type': 'application/json' },
    })
    const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
      const path = new URL(url).pathname
      if (path === '/api/health') return response({ status: 'healthy' })
      if (path === '/api/v1/facilities') return response({ items: [{ id: 1, name: 'Garage' }], total: 1 })
      if (path === '/api/v1/recordings/test-id/start' && options?.method === 'POST') {
        started = true
        return response({ ...recording, status: 'completed', sampled_frames: 2,
          total_spaces: 0, available: 0, occupied: 0, uncertain: 0 })
      }
      if (path.endsWith('/frames')) return response({ items: [
        { frame_number: 0, video_time_seconds: 0, spaces: [{ space_id: 'bay1',
          polygon: [[0.1, 0.1], [0.3, 0.1], [0.3, 0.3]], status: 'uncertain',
          detection_confidence: 0.69, occupancy_confidence: 0.518 }] },
        { frame_number: 30, video_time_seconds: 1, spaces: [] },
      ], total: 2 })
      if (path === '/api/v1/recordings') return response({ items: [started
        ? { ...recording, status: 'completed', sampled_frames: 2, total_spaces: 0,
            available: 0, occupied: 0, uncertain: 0 } : recording], total: 1 })
      return response({})
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<MemoryRouter initialEntries={['/recordings']}><App /></MemoryRouter>)
    const start = await screen.findByRole('button', { name: /start processing/i })
    fireEvent.click(screen.getByRole('checkbox', { name: /authorized to process/i }))
    fireEvent.click(start)
    await screen.findByText('Counts below match selected frame 0 at 0.00s.')
    expect(screen.getByText('Detected spaces').nextElementSibling).toHaveTextContent('1')
    expect(screen.getByText('Uncertain').nextElementSibling).toHaveTextContent('1')
    expect(screen.getByText(/bay1 · uncertain/i)).toBeInTheDocument()
    expect(screen.queryByText(/No parking bays were detected/)).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/test-id/start'),
      expect.objectContaining({ method: 'POST' }))
    expect(screen.getByText(/Uncertain candidates remain visible/)).toBeInTheDocument()
  })
})
