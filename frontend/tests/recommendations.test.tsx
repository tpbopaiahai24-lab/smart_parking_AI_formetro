import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App'

afterEach(() => vi.unstubAllGlobals())
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), {
  status, headers: { 'Content-Type': 'application/json' },
})
const facility = {
  facility_id: 1, name: 'Test garage', address: 'Test address', description: null,
  access_type: 'public', accessible: true, parking_category: 'garage', capacity: 5,
  availability: 'confirmed', recommended: true, confirmed_available: 2, compatible_available: 2,
  confirmed_occupied: 3, estimated_available: null, estimated_occupied: null, uncertain: 0,
  unknown_spaces: 0, occupancy_percentage: 60, last_updated: '2026-01-01T00:00:00Z',
  reasons: ['Recent manual observations.'], forecasts: [], forecast_note: 'Insufficient history.',
}
function page() { return render(<MemoryRouter initialEntries={['/recommendations']}><App /></MemoryRouter>) }

describe('recommendations', () => {
  it('renders returned recommendations and submits preferences', async () => {
    const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
      if (url.includes('/recommendations/evaluate')) return response({
        items: [facility], freshness_minutes: 15, ranking: 'Ranked by confirmed availability.',
      })
      return response({ status: 'healthy' })
    })
    vi.stubGlobal('fetch', fetchMock)
    page()
    await screen.findByText('Recommended', { selector: 'span' })
    expect(screen.getByText('Recent manual observations.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Vehicle type'), { target: { value: 'car' } })
    fireEvent.click(screen.getByLabelText('Accessibility required'))
    fireEvent.click(screen.getByRole('button', { name: 'Evaluate facilities' }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/recommendations/evaluate'), expect.objectContaining({
        body: JSON.stringify({ vehicle_type: 'car', accessibility_required: true }),
      })))
  })
  it('shows empty and error states without fabricated facilities', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => url.includes('/recommendations/evaluate')
      ? response({ items: [], freshness_minutes: 15, ranking: 'Rules' }) : response({ status: 'healthy' })))
    const view = page()
    await screen.findByText('No confidently recommended facilities')
    view.unmount()
    vi.stubGlobal('fetch', vi.fn(async () => response({ detail: 'Database unavailable' }, 503)))
    page()
    await screen.findByRole('alert')
    expect(screen.getByText('Database unavailable')).toBeInTheDocument()
  })
})
