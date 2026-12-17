import { useCallback } from 'react'
import { ArrowLeft } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import TokenPass from '../../components/TokenPass.jsx'
import { Alert, Brand, FairnessBreakdown, LangToggle, OfflineBanner, Spinner, Timeline } from '../../components/parts.jsx'
import useLive from '../../hooks/useLive.js'
import { useLang } from '../../i18n.jsx'
import { publicApi } from '../../services/api.js'

export default function Track() {
  const { code } = useParams()
  const { t } = useLang()
  const load = useCallback(() => publicApi.track(code), [code])
  const { data, error, offline } = useLive(load)
  return <div className="narrow-page">
    <header className="topbar"><Brand /><LangToggle /></header>
    <OfflineBanner show={offline} />
    <h1 className="page-title">{t('track.title')}</h1>
    {!data && !error && <Spinner />}
    {!data && error && <><Alert>{error === 'No token found for this code' ? t('track.notFound') : error}</Alert><Link className="btn ghost" to="/"><ArrowLeft size={16} />{t('track.home')}</Link></>}
    {data && <div className="stack">
      <p className="muted">{data.mandi_name} · {data.farmer} · {data.vehicle}</p>
      <TokenPass token={data} />
      {data.status === 'waiting' && <FairnessBreakdown token={data} bound={data.fairness_bound} />}
      <Timeline events={data.timeline} />
    </div>}
  </div>
}
