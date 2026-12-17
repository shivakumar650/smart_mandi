import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, Sparkles } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { Alert, Spinner } from '../../components/parts.jsx'
import useLive from '../../hooks/useLive.js'
import { formatDateTime, formatRupees } from '../../i18n.jsx'
import { adminApi, getErrorMessage, publicApi } from '../../services/api.js'

const CHECK = { match: 'Crop matches the photo', mismatch: 'Declared crop differs from the photo', unverified: 'The model could not verify this crop', confirmed: 'Confirmed by an inspector' }
const SOURCES = { trained_model: 'Trained model', model_unavailable: 'Model unavailable', demo_data: 'Simulated record' }

export default function SubmissionReview() {
  const { submissionId } = useParams()
  const load = useCallback(() => adminApi.submission(submissionId), [submissionId])
  const { data, error, reload } = useLive(load)
  const [image, setImage] = useState(null)
  const [crops, setCrops] = useState([])
  const [choice, setChoice] = useState('')
  const [actionError, setActionError] = useState('')

  useEffect(() => { publicApi.crops().then(setCrops).catch(() => {}) }, [])
  useEffect(() => { if (data) setChoice((current) => current || data.crop.key) }, [data])
  useEffect(() => {
    if (!data?.has_image) return undefined
    let url
    adminApi.image(submissionId).then((blob) => { url = URL.createObjectURL(blob); setImage(url) }).catch(() => {})
    return () => { if (url) URL.revokeObjectURL(url) }
  }, [data?.has_image, submissionId])

  async function act(action) {
    setActionError('')
    try {
      await action()
      await reload()
    } catch (requestError) {
      setActionError(getErrorMessage(requestError))
    }
  }

  if (!data) return error ? <Alert>{error}</Alert> : <Spinner />
  const { ai, token } = data
  return <div className="op-page">
    <Link className="back-link" to="/operator"><ArrowLeft size={14} />Control room</Link>
    <header className="op-head"><div><h1>{token ? `Token ${token.short}` : `Submission #${data.id}`}</h1><p className="muted">{data.farmer.name} · {data.farmer.village} · {data.vehicle.registration}</p></div>{token && <span className={`pill s-${token.status}`}>{token.status.replace('_', ' ')}</span>}</header>
    <Alert>{error || actionError}</Alert>
    <div className="review-grid">
      <section className="op-panel">{image ? <img className="review-photo" src={image} alt={`Crop photo for submission ${data.id}`} /> : <p className="muted pad">No photo on this record.</p>}</section>
      <div className="stack">
        <section className="op-panel pad">
          <h3>Crop check</h3>
          <p className={`check-line ${data.crop_check}`}>{CHECK[data.crop_check]}</p>
          <dl className="facts">
            <div><dt>Declared</dt><dd>{data.crop.name}</dd></div>
            <div><dt>Identified</dt><dd>{ai?.identified ? <><Sparkles size={13} /> {ai.identified.name}{ai.confidence != null ? ` · ${Math.round(ai.confidence * 100)}%` : ''}</> : '—'}</dd></div>
            <div><dt>Source</dt><dd>{SOURCES[ai?.source] || '—'}{ai?.model_version && ai.model_version !== 'demo' ? ` · ${ai.model_version}` : ''}</dd></div>
          </dl>
          {ai?.candidates?.length > 0 && <ul className="candidate-list">{ai.candidates.map((row) => <li key={row.crop}><span>{row.crop.replace('_', ' ')}</span><i style={{ width: `${row.confidence * 100}%` }} /><b>{Math.round(row.confidence * 100)}%</b></li>)}</ul>}
          <div className="inline-form">
            <select value={choice} onChange={(event) => setChoice(event.target.value)} aria-label="Crop after inspection">{crops.map((crop) => <option key={crop.key} value={crop.key}>{crop.name}</option>)}</select>
            <button className="btn primary small" onClick={() => act(() => adminApi.confirmCrop(data.id, choice))}>Confirm crop</button>
          </div>
        </section>
        <section className="op-panel pad">
          <h3>Grade</h3>
          <p className="muted small">Model output covers wheat seed close-ups only. An inspector's grade always wins.</p>
          <div className="segmented">{['Good', 'Medium', 'Poor'].map((grade) => <button key={grade} className={data.grade === grade ? 'on' : ''} onClick={() => act(() => adminApi.grade(data.id, grade))}>{grade}</button>)}</div>
        </section>
        <section className="op-panel pad">
          <h3>Load</h3>
          <dl className="facts">
            <div><dt>Quantity</dt><dd>{data.quantity} qtl</dd></div>
            <div><dt>Moisture</dt><dd>{data.moisture != null ? `${data.moisture}%` : 'Not recorded'}</dd></div>
            <div><dt>Predicted unload</dt><dd>{data.duration ? `${Math.round(data.duration.minutes)} min` : '—'}</dd></div>
            {data.estimate && <div><dt>Estimated value</dt><dd>{formatRupees(data.estimate.low)} – {formatRupees(data.estimate.high)}</dd></div>}
          </dl>
        </section>
        {data.timeline.length > 0 && <section className="op-panel pad"><h3>Audit trail</h3><ol className="timeline">{data.timeline.map((event, index) => <li key={index}><b>{event.kind.replaceAll('_', ' ')}</b>{event.detail?.reason && <small>{event.detail.reason}</small>}<time>{formatDateTime(event.at, 'en')}</time></li>)}</ol></section>}
      </div>
    </div>
  </div>
}
