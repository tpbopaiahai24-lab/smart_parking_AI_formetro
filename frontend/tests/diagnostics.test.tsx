import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { RecordingDiagnostics } from '../src/components/RecordingDiagnostics'

afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals() })

describe('developer diagnostics', () => {
  it('stays hidden without frontend opt-in', () => {
    vi.stubEnv('VITE_ENABLE_DEVELOPER_DIAGNOSTICS', 'false')
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    render(<RecordingDiagnostics id="test" />)
    expect(screen.queryByText('Developer diagnostics')).not.toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })
  it('shows results only when the backend also enables diagnostics', async () => {
    vi.stubEnv('VITE_ENABLE_DEVELOPER_DIAGNOSTICS', 'true')
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const body = url.endsWith('/settings') ? { enabled: true } : {
        status: 'completed', error: null, sampled_frames: 1,
        totals: { baseline: { boxes: 0, accepted: 0, rejected: 0 } },
        probe_confidence_bins: [0, 1], frames: [{ frame_number: 0, seconds: 0,
          variants: { baseline: { boxes: 0, accepted: 0, rejections: {} } } }],
      }
      return new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } })
    }))
    render(<RecordingDiagnostics id="test" />)
    await screen.findByText('Developer diagnostics')
    await screen.findByText('Frames processed: 1')
    expect(screen.getByAltText(/Diagnostic masks and boxes/)).toBeInTheDocument()
  })
})
