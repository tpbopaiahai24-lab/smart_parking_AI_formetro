import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import App from '../src/App'

const facility = { id: 1, name: 'Test garage', address: 'Test address', description: null }
const zone = { id: 2, facility_id: 1, name: 'North', floor: '2', description: null }
const slot = { id: 3, zone_id: 2, slot_code: 'N3', vehicle_type: 'car', status: 'unknown' }
const response = (body: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(body), {
  status, headers: { 'Content-Type': 'application/json' },
})
const page = () => ({ items: [], total: 0, limit: 100, offset: 0 })
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); sessionStorage.clear() })

describe('server-backed My Parking', () => {
  it('creates, completes and deletes through the API', async () => {
    let records: Record<string, unknown>[] = []
    const fetchMock = vi.fn(async (url: string, options: RequestInit = {}) => {
      if (url.includes('/facilities')) return response({ ...page(), items: [facility], total: 1 })
      if (url.includes('/zones')) return response({ ...page(), items: [zone], total: 1 })
      if (url.includes('/slots')) return response({ ...page(), items: [slot], total: 1 })
      if (url.includes('/my-parking/sessions')) {
        if (options.method === 'POST') {
          const body = JSON.parse(String(options.body)) as Record<string, unknown>
          const record = { ...body, id: 7, status: 'active', ended_at: null, created_at: body.started_at, updated_at: body.started_at }
          records = [record]
          return response(record, 201)
        }
        if (options.method === 'PATCH') {
          records = records.map(r => ({ ...r, status: 'completed', ended_at: new Date().toISOString() }))
          return response(records[0])
        }
        if (options.method === 'DELETE') { records = []; return response(null, 204) }
        return response({ ...page(), items: records, total: records.length })
      }
      return response({ status: 'healthy' })
    })
    vi.stubGlobal('fetch', fetchMock)
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    render(<MemoryRouter initialEntries={['/my-parking']}><App /></MemoryRouter>)
    await screen.findAllByRole('option', { name: 'Test garage' })
    await screen.findByText('No active parking location recorded.')
    fireEvent.change(screen.getByLabelText('Facility', { exact: true }), { target: { value: '1' } })
    fireEvent.change(screen.getByLabelText('Zone / level (optional)'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('Parking slot (optional)'), { target: { value: '3' } })
    fireEvent.change(screen.getByLabelText('Vehicle nickname (optional)'), { target: { value: 'Blue' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save parking location' }))
    await screen.findByText('Parking location saved.')
    await screen.findByRole('button', { name: 'Complete session' })
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/my-parking/sessions'), expect.objectContaining({
      method: 'POST', body: expect.stringContaining('"slot_id":3'),
    }))
    fireEvent.click(screen.getByRole('button', { name: 'Complete session' }))
    await screen.findByText('Parking session completed.')
    await screen.findByText('Blue · Completed')
    fireEvent.change(screen.getByLabelText('Search nickname'), { target: { value: 'missing' } })
    expect(screen.getByText('No parking records match this view.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Search nickname'), { target: { value: 'Blue' } })
    fireEvent.click(screen.getByText('Session details'))
    fireEvent.click(screen.getByRole('button', { name: 'Delete record' }))
    await screen.findByText('Parking record deleted.')
    await waitFor(() => expect(records).toHaveLength(0))
    expect(sessionStorage.length).toBe(0)
  })
  it('shows API errors without falling back to browser storage', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => url.includes('/my-parking/sessions')
      ? response({ detail: 'My Parking requires an authenticated user identity provider' }, 503)
      : response(page())))
    render(<MemoryRouter initialEntries={['/my-parking']}><App /></MemoryRouter>)
    await screen.findByText(/requires an authenticated user identity provider/)
    expect(screen.getByRole('button', { name: 'Save parking location' })).toBeDisabled()
    expect(sessionStorage.length).toBe(0)
  })
})
