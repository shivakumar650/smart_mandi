import { useEffect, useRef, useState } from 'react'
import { Camera, CheckCircle2, LoaderCircle, ScanLine, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Alert } from '../../components/parts.jsx'
import { adminApi, getErrorMessage } from '../../services/api.js'

function Scanner({ onCode, onClose }) {
  const video = useRef(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let stream
    let frame
    let stopped = false
    async function start() {
      try {
        const detector = new window.BarcodeDetector({ formats: ['qr_code'] })
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
        video.current.srcObject = stream
        await video.current.play()
        const scan = async () => {
          if (stopped) return
          const codes = await detector.detect(video.current).catch(() => [])
          if (codes[0]) { onCode(codes[0].rawValue); return }
          frame = requestAnimationFrame(scan)
        }
        scan()
      } catch {
        setError('The camera could not be opened. Type the code instead.')
      }
    }
    start()
    return () => {
      stopped = true
      cancelAnimationFrame(frame)
      stream?.getTracks().forEach((track) => track.stop())
    }
  }, [onCode])
  return <div className="scanner"><video ref={video} muted playsInline /><button className="icon-btn" aria-label="Close scanner" onClick={onClose}><X size={18} /></button><Alert>{error}</Alert></div>
}

export default function Gate() {
  const [code, setCode] = useState('')
  const [token, setToken] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [scanning, setScanning] = useState(false)
  const [done, setDone] = useState('')
  const canScan = 'BarcodeDetector' in window

  async function find(value) {
    const needle = value.trim().replace(/\/+$/, '').split('/').pop()
    if (!needle) return
    setBusy(true)
    setError('')
    setDone('')
    setScanning(false)
    try {
      setToken(await adminApi.gateLookup(needle))
    } catch (requestError) {
      setToken(null)
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  async function checkIn() {
    setBusy(true)
    setError('')
    try {
      await adminApi.gateCheckIn(token.id)
      setDone(`Token ${token.short} is checked in.`)
      setToken(await adminApi.gateLookup(token.public_code))
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  return <div className="op-page narrow">
    <header className="op-head"><div><h1>Gate check-in</h1><p className="muted">Scan the QR slip, or type the tracking code or token number.</p></div></header>
    <form className="gate-form" onSubmit={(event) => { event.preventDefault(); find(code) }}>
      <input value={code} onChange={(event) => setCode(event.target.value)} placeholder="A7KP3M or 0012" autoFocus aria-label="Tracking code or token number" />
      <button className="btn dark" disabled={busy}>{busy ? <LoaderCircle className="spin" size={16} /> : <ScanLine size={16} />}Find</button>
      {canScan && <button type="button" className="btn ghost" onClick={() => setScanning(true)}><Camera size={16} />Scan</button>}
    </form>
    {scanning && <Scanner onCode={find} onClose={() => setScanning(false)} />}
    <Alert>{error}</Alert>
    <Alert tone="good">{done}</Alert>
    {token && <section className="op-panel pad gate-result">
      <div className="gate-result-top"><span className="token-chip big">{token.short}</span><span className={`pill s-${token.status}`}>{token.status.replace('_', ' ')}</span></div>
      <dl className="facts"><div><dt>Farmer</dt><dd>{token.farmer}</dd></div><div><dt>Vehicle</dt><dd>{token.vehicle}</dd></div><div><dt>Load</dt><dd>{token.crop.name} · {token.quantity} qtl</dd></div><div><dt>Bay</dt><dd>{token.bay || '—'}</dd></div></dl>
      <div className="form-nav">{token.status === 'booked' && <button className="btn primary big" disabled={busy} onClick={checkIn}><CheckCircle2 size={18} />Check in</button>}<Link className="btn ghost" to={`/operator/submissions/${token.submission_id}`}>Open details</Link></div>
    </section>}
  </div>
}
