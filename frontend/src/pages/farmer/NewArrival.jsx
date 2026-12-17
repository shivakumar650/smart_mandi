import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, Camera, CheckCircle2, CircleAlert, Clock3, LoaderCircle, MapPin, RefreshCw, Sparkles } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import ArrivalConfirmation from '../../components/ArrivalConfirmation.jsx'
import { Alert, Spinner, Stepper } from '../../components/parts.jsx'
import { formatDateTime, formatHour, useLang } from '../../i18n.jsx'
import { farmerApi, getErrorMessage, publicApi } from '../../services/api.js'

const MAX_EDGE = 1280
const JPEG_QUALITY = 0.85
const SAMPLES = ['tomato', 'wheat', 'onion', 'maize']

// Phone photos often exceed the 4.5 MB request limit, so they are shrunk here before upload.
async function compress(file) {
  const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' })
  const scale = Math.min(MAX_EDGE / Math.max(bitmap.width, bitmap.height), 1)
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(bitmap.width * scale)
  canvas.height = Math.round(bitmap.height * scale)
  canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height)
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', JPEG_QUALITY))
  return new File([blob], 'crop.jpg', { type: 'image/jpeg' })
}

function PhotoResult({ analysis, crops }) {
  const { t, cropName } = useLang()
  const byKey = (key) => crops.find((crop) => crop.key === key) || { name: key, name_hi: key }
  const issues = analysis.issues.filter((issue) => issue !== 'not_a_crop')
  const notCrop = analysis.issues.includes('not_a_crop')
  return <div className="ai-result">
    {!analysis.available ? <p className="ai-line warn"><CircleAlert size={18} />{t('new.noModel')}</p>
      : notCrop ? <p className="ai-line warn"><CircleAlert size={18} />{t('new.notCrop')}</p>
        : analysis.crop ? <div className="ai-hit"><Sparkles size={18} /><div><small>{t('new.found')}</small><b>{cropName(byKey(analysis.crop))}</b></div><span>{Math.round(analysis.confidence * 100)}% {t('new.confidence')}</span></div>
          : <p className="ai-line warn"><CircleAlert size={18} />{t('new.unsure')}</p>}
    {issues.map((issue) => <p key={issue} className="ai-line warn"><CircleAlert size={16} />{t(`new.issue.${issue}`)}</p>)}
    {analysis.available && !notCrop && analysis.candidates.length > 1 && <p className="muted small">{t('new.alternatives')}: {analysis.candidates.filter((row) => row.crop !== analysis.crop && row.crop !== 'not_crop').slice(0, 2).map((row) => cropName(byKey(row.crop))).join(', ')}</p>}
    {analysis.quality && <p className="ai-grade"><b>{t('new.grade')}: {analysis.quality}</b><small>{t('new.gradeNote')}</small></p>}
  </div>
}

function PhotoStep({ photo, setPhoto, analysis, setAnalysis, crops, onNext }) {
  const { t } = useLang()
  const input = useRef(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const preview = useMemo(() => (photo ? URL.createObjectURL(photo) : null), [photo])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])

  async function use(source) {
    setBusy(true)
    setError('')
    setAnalysis(null)
    try {
      const file = await compress(source)
      setPhoto(file)
      const payload = new FormData()
      payload.append('image', file)
      setAnalysis(await farmerApi.analyze(payload))
    } catch (requestError) {
      setPhoto(null)
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
      if (input.current) input.current.value = ''
    }
  }

  async function useSample(name) {
    setBusy(true)
    const response = await fetch(`/samples/${name}.jpg`)
    use(new File([await response.blob()], `${name}.jpg`, { type: 'image/jpeg' }))
  }

  return <div className="stack">
    <div><h2>{t('new.photoTitle')}</h2><p className="muted">{t('new.photoSub')}</p></div>
    <Alert>{error}</Alert>
    <input ref={input} type="file" accept="image/*" capture="environment" hidden onChange={(event) => event.target.files?.[0] && use(event.target.files[0])} />
    {preview ? <div className="photo-frame"><img src={preview} alt="Crop to be checked" />{busy && <div className="scan"><LoaderCircle className="spin" size={22} />{t('new.checking')}</div>}</div>
      : <button type="button" className="photo-drop" onClick={() => input.current?.click()} disabled={busy}>{busy ? <LoaderCircle className="spin" size={34} /> : <Camera size={34} />}<b>{busy ? t('new.checking') : t('new.camera')}</b></button>}
    {analysis && <PhotoResult analysis={analysis} crops={crops} />}
    {analysis && <p className="note">{t('new.aiLimit')}</p>}
    {preview && !busy && <button type="button" className="btn ghost full" onClick={() => input.current?.click()}><RefreshCw size={16} />{t('new.retake')}</button>}
    {!preview && <div><p className="muted small">{t('new.samples')}</p><div className="sample-row">{SAMPLES.map((name) => <button type="button" key={name} onClick={() => useSample(name)} disabled={busy}><img src={`/samples/${name}.jpg`} alt={name} /></button>)}</div></div>}
    <button type="button" className="btn primary big full" disabled={!photo || busy || !analysis || analysis.issues.includes('not_a_crop')} onClick={onNext}>{t('common.continue')}<ArrowRight size={18} /></button>
  </div>
}

function LoadStep({ form, setForm, vehicles, crops, analysis, onBack, onNext }) {
  const { t, cropName } = useLang()
  const vehicle = vehicles.find((row) => String(row.id) === form.vehicle_id)
  const over = vehicle && Number(form.quantity) > vehicle.capacity
  const identified = analysis?.crop
  const mismatch = identified && form.crop_type && identified !== form.crop_type
  const identifiedCrop = crops.find((crop) => crop.key === identified) || (identified ? { name: identified, name_hi: identified } : null)
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value })
  return <form className="form" onSubmit={(event) => { event.preventDefault(); if (!over) onNext() }}>
    <label>{t('new.crop')}<select value={form.crop_type} onChange={set('crop_type')} required><option value="">{t('new.chooseCrop')}</option>{crops.map((crop) => <option key={crop.key} value={crop.key}>{cropName(crop)}</option>)}</select></label>
    {identified && <Alert tone="warn">{t('new.verifySuggestion', { crop: cropName(identifiedCrop) })}</Alert>}
    {mismatch && <Alert tone="warn">{t('new.mismatch', { crop: cropName(identifiedCrop) })}</Alert>}
    <label>{t('new.vehicle')}<select value={form.vehicle_id} onChange={set('vehicle_id')} required>{vehicles.map((row) => <option key={row.id} value={row.id}>{row.registration_number} · {row.vehicle_type}</option>)}</select></label>
    <label>{t('new.quantity')}<input type="number" inputMode="decimal" min="0.1" step="0.1" value={form.quantity} onChange={set('quantity')} required /></label>
    {over && <Alert>{t('new.capacity', { n: vehicle.capacity })}</Alert>}
    <label>{t('new.moisture')}<input type="number" inputMode="decimal" min="0" max="100" step="0.1" value={form.moisture_reading} onChange={set('moisture_reading')} /><small>{t('new.moistureHint')}</small></label>
    <div className="form-nav"><button type="button" className="btn ghost" onClick={onBack}><ArrowLeft size={16} />{t('common.back')}</button><button className="btn primary big" disabled={over}>{t('common.continue')}<ArrowRight size={18} /></button></div>
  </form>
}

function isoDay(offset) {
  const date = new Date(Date.now() + 19800000 + offset * 86400000)
  return date.toISOString().slice(0, 10)
}

function ArrivalStep({ onBack, submit, busy, error }) {
  const { t, lang } = useLang()
  const [mode, setMode] = useState('now')
  const [confirming, setConfirming] = useState(false)
  const [day, setDay] = useState(0)
  const [slots, setSlots] = useState(null)
  const [chosen, setChosen] = useState('')
  useEffect(() => {
    if (mode !== 'book') return
    setSlots(null)
    setChosen('')
    farmerApi.slots(isoDay(day)).then((data) => setSlots(data.slots)).catch(() => setSlots([]))
  }, [mode, day])
  const known = (slots ?? []).filter((slot) => slot.available && slot.expected_wait != null)
  const quietest = known.length ? known.reduce((best, slot) => (slot.expected_wait < best.expected_wait ? slot : best)).hour : null
  return <div className="stack">
    <h2>{t('new.arrivalTitle')}</h2>
    <Alert>{error}</Alert>
    <div className="choice-grid">
      <button type="button" className={mode === 'now' ? 'on' : ''} onClick={() => setMode('now')}><MapPin size={20} /><b>{t('new.now')}</b><small>{t('new.nowSub')}</small></button>
      <button type="button" className={mode === 'book' ? 'on' : ''} onClick={() => setMode('book')}><Clock3 size={20} /><b>{t('new.book')}</b><small>{t('new.bookSub')}</small></button>
    </div>
    {mode === 'book' && <>
      <div className="segmented">{['common.today', 'common.tomorrow'].map((label, index) => <button type="button" key={label} className={day === index ? 'on' : ''} onClick={() => setDay(index)}>{t(label)}</button>)}</div>
      {!slots ? <Spinner /> : <div className="slot-grid">{slots.map((slot) => <button type="button" key={slot.hour} disabled={!slot.available} className={chosen === slot.start ? 'on' : ''} onClick={() => setChosen(slot.start)}>
        <b>{formatHour(slot.hour, lang)}</b>
        <small>{slot.booked >= slot.capacity ? t('new.slotFull') : slot.expected_wait != null ? `~${slot.expected_wait} ${t('common.min')}` : `${slot.capacity - slot.booked} ${t('new.slotLeft')}`}</small>
        {slot.hour === quietest && <i>{t('new.quiet')}</i>}
      </button>)}</div>}
    </>}
    <div className="form-nav"><button type="button" className="btn ghost" onClick={onBack} disabled={busy}><ArrowLeft size={16} />{t('common.back')}</button>
      <button type="button" className="btn primary big" disabled={busy || (mode === 'book' && !chosen)} onClick={() => setConfirming(true)}><CheckCircle2 size={18} />{t('new.getToken')}</button></div>
    {confirming && <ArrivalConfirmation
      arrival={mode === 'book' ? formatDateTime(chosen, lang) : t('new.now')}
      busy={busy}
      error={error}
      onCancel={() => setConfirming(false)}
      onConfirm={() => submit(mode === 'book' ? chosen : null)}
    />}
  </div>
}

export default function NewArrival() {
  const { t } = useLang()
  const navigate = useNavigate()
  const [step, setStep] = useState(0)
  const [vehicles, setVehicles] = useState(null)
  const [crops, setCrops] = useState([])
  const [photo, setPhoto] = useState(null)
  const [analysis, setAnalysis] = useState(null)
  const [form, setForm] = useState({ crop_type: '', vehicle_id: '', quantity: '', moisture_reading: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    farmerApi.vehicles().then((rows) => { setVehicles(rows); if (rows[0]) setForm((current) => ({ ...current, vehicle_id: String(rows[0].id) })) }).catch((requestError) => { setVehicles([]); setError(getErrorMessage(requestError)) })
    publicApi.crops().then(setCrops).catch(() => {})
  }, [])
  useEffect(() => { if (analysis?.crop) setForm((current) => ({ ...current, crop_type: analysis.crop })) }, [analysis])

  async function submit(bookedFor) {
    setBusy(true)
    setError('')
    const payload = new FormData()
    payload.append('vehicle_id', form.vehicle_id)
    payload.append('crop_type', form.crop_type)
    payload.append('quantity', form.quantity)
    if (form.moisture_reading !== '') payload.append('moisture_reading', form.moisture_reading)
    if (bookedFor) payload.append('booked_for', bookedFor)
    payload.append('image', photo)
    try {
      const created = await farmerApi.createSubmission(payload)
      navigate(`/farmer/tokens/${created.id}`, { replace: true })
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  if (!vehicles) return <Spinner />
  if (!vehicles.length) return <section className="empty"><h2>{t('home.noVehicle')}</h2><p>{t('new.noVehicles')}</p><Alert>{error}</Alert><Link className="btn primary big" to="/farmer/vehicles">{t('home.addVehicle')}</Link></section>
  return <div className="stack">
    <h1 className="page-title tight">{t('new.title')}</h1>
    <Stepper steps={[t('new.step1'), t('new.step2'), t('new.step3')]} current={step} />
    {step === 0 && <PhotoStep photo={photo} setPhoto={setPhoto} analysis={analysis} setAnalysis={setAnalysis} crops={crops} onNext={() => setStep(1)} />}
    {step === 1 && <LoadStep form={form} setForm={setForm} vehicles={vehicles} crops={crops} analysis={analysis} onBack={() => setStep(0)} onNext={() => setStep(2)} />}
    {step === 2 && <ArrivalStep onBack={() => setStep(1)} submit={submit} busy={busy} error={error} />}
  </div>
}
