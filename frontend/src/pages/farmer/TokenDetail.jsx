import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, Ban, CheckCircle2, CircleAlert, MapPin, Sparkles } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import TokenPass from '../../components/TokenPass.jsx'
import { Alert, FairnessBreakdown, OfflineBanner, Spinner, Timeline } from '../../components/parts.jsx'
import useLive from '../../hooks/useLive.js'
import { formatRupees, useLang } from '../../i18n.jsx'
import { farmerApi, getErrorMessage } from '../../services/api.js'

const CHECK_ICONS = { match: CheckCircle2, confirmed: CheckCircle2, mismatch: CircleAlert, unverified: CircleAlert }

export default function TokenDetail() {
  const { submissionId } = useParams()
  const { t, cropName } = useLang()
  const load = useCallback(() => farmerApi.submission(submissionId), [submissionId])
  const { data, error, offline, reload } = useLive(load)
  const [image, setImage] = useState(null)
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!data?.has_image || image) return undefined
    let url
    farmerApi.image(submissionId).then((blob) => { url = URL.createObjectURL(blob); setImage(url) }).catch(() => {})
    return () => { if (url) URL.revokeObjectURL(url) }
  }, [data?.has_image, submissionId]) // eslint-disable-line react-hooks/exhaustive-deps

  async function act(action) {
    setBusy(true)
    setActionError('')
    try {
      await action()
      await reload()
    } catch (requestError) {
      setActionError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  if (!data) return error ? <Alert>{t('detail.notFound')}</Alert> : <Spinner />
  const { token, ai } = data
  const CheckIcon = CHECK_ICONS[data.crop_check] || CircleAlert
  const perishable = data.crop.perishability !== 'low'
  const needsReview = perishable && ['mismatch', 'unverified'].includes(data.crop_check)
  const canCancel = token && ['booked', 'waiting', 'called'].includes(token.status)
  return <div className="stack">
    <OfflineBanner show={offline} />
    <Link to="/farmer" className="back-link no-print"><ArrowLeft size={15} />{t('nav.home')}</Link>
    <Alert>{actionError}</Alert>
    {token && <TokenPass token={token} cropLine={`${cropName(data.crop)} · ${data.quantity} ${t('common.qtl')} · ${data.vehicle.registration}`} actions={<div className="slip-actions no-print">
      {token.status === 'booked' && <button type="button" className="btn primary big full" disabled={busy} onClick={() => act(() => farmerApi.checkIn(token.id))}><MapPin size={18} />{t('token.checkIn')}</button>}
      {canCancel && <button type="button" className="btn danger-ghost full" disabled={busy} onClick={() => window.confirm(t('token.confirmCancel')) && act(() => farmerApi.cancel(token.id))}><Ban size={15} />{t('token.cancel')}</button>}
    </div>} />}
    {token?.status === 'waiting' && <FairnessBreakdown token={token} bound={data.fairness_bound} needsReview={needsReview} />}
    <section className="card no-print">
      <h3>{t('detail.ai')}</h3>
      <div className="ai-summary">
        {image && <img src={image} alt={cropName(data.crop)} />}
        <dl>
          <div><dt>{t('detail.declared')}</dt><dd>{cropName(data.crop)}</dd></div>
          {ai?.identified && <div><dt>{t('detail.identified')}</dt><dd><Sparkles size={14} />{cropName(ai.identified)}{ai.confidence != null ? ` · ${Math.round(ai.confidence * 100)}%` : ''}</dd></div>}
          <div><dt>{t('detail.grade')}</dt><dd>{data.grade || t('detail.noGrade')}</dd></div>
        </dl>
      </div>
      <p className={`check-line ${data.crop_check}`}><CheckIcon size={16} />{t(`detail.${data.crop_check}`)}</p>
    </section>
    {data.duration && token?.status !== 'completed' && <section className="card row-card no-print"><span>{t('detail.time')}</span><b>{Math.round(data.duration.minutes)} {t('common.min')}</b></section>}
    {data.estimate && <section className="card"><h3>{t('detail.value')}</h3><p className="value-range">{formatRupees(data.estimate.low)} – {formatRupees(data.estimate.high)}</p><p className="note">{t('detail.valueNote')}</p></section>}
    <Timeline events={data.timeline} />
  </div>
}
