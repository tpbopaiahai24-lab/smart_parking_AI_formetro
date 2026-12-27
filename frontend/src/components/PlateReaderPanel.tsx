import { useState } from 'react'
import { apiUrl } from '../services/api'

type Result = { text?: string | null; confidence?: number | null; candidates?: { box: number[]; text: string; confidence: number | null }[]; image_stored: false; notice: string }

export function PlateReaderPanel() {
  const [consent, setConsent] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [mode, setMode] = useState<'frame' | 'crop'>('frame')
  const [result, setResult] = useState<Result | null>(null)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  async function readPlate() {
    if (!file || !consent) return
    setBusy(true); setMessage(''); setResult(null)
    try {
      const response = await fetch(apiUrl(`/api/v1/plates/recognize-${mode}`), {
        method: 'POST', headers: { 'Content-Type': file.type, 'X-Privacy-Consent': 'true' }, body: await file.arrayBuffer(),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Plate OCR failed.')
      setResult(data as Result)
    } catch (error) { setMessage(error instanceof Error ? error.message : 'Plate OCR failed.') }
    finally { setBusy(false) }
  }
  return <section className="panel register-panel"><h2>Number-plate reading</h2>
    <p className="help-text">Optional OCR. The image is processed for one request and not saved. Full-frame mode uses a general OpenCV cascade; crop mode sends one plate crop directly to OCR.</p>
    <label className="analytics-label">Mode<select value={mode} onChange={event => { setMode(event.target.value as typeof mode); setResult(null) }}>
      <option value="frame">Find candidates in a still frame</option><option value="crop">Read a cropped plate</option>
    </select></label>
    <label className="analytics-label">{mode === 'frame' ? 'Still frame' : 'Plate crop'} (JPEG, PNG, or WebP)<input type="file" accept="image/jpeg,image/png,image/webp"
      onChange={event => { setFile(event.target.files?.[0] ?? null); setResult(null); setMessage('') }} /></label>
    <label className="consent-line"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} />
      I have permission to process this plate image and consent to one-time OCR.</label>
    <button className="primary-button" disabled={!file || !consent || busy} onClick={readPlate}>{busy ? 'Reading…' : 'Read plate'}</button>
    {message && <p role="alert" className="notice error">{message}</p>}
    {result && <div className="notice neutral" role="status">{result.candidates ? result.candidates.length ? result.candidates.map((c, i) => <p key={i}><strong>Candidate: {c.text}</strong> · OCR confidence {c.confidence == null ? 'unavailable' : `${Math.round(c.confidence * 100)}%`} · box {c.box.join(', ')}</p>) : <strong>No plate candidates detected.</strong> : <><strong>Candidate: {result.text ?? 'No readable text'}</strong><p>OCR confidence {result.confidence == null ? 'unavailable' : `${Math.round(result.confidence * 100)}%`}. Verify manually.</p></>}
      <small>{result.notice}</small></div>}
  </section>
}
