import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Alert, Spinner, StatusPill } from '../../components/parts.jsx'
import useLive from '../../hooks/useLive.js'
import { formatDateTime, useLang } from '../../i18n.jsx'
import { farmerApi } from '../../services/api.js'

export default function History() {
  const { t, lang, cropName } = useLang()
  const { data, error } = useLive(farmerApi.submissions)
  if (!data) return error ? <Alert>{error}</Alert> : <Spinner />
  return <div className="stack">
    <h1 className="page-title tight">{t('hist.title')}</h1>
    {data.length === 0 ? <p className="empty">{t('hist.empty')}</p> : <div className="stack-small">{data.map((row) => <Link key={row.id} to={`/farmer/tokens/${row.id}`} className="list-row">
      <span><b>{cropName(row.crop)} · {row.quantity} {t('common.qtl')}</b><small>{row.token?.token_number} · {formatDateTime(row.created_at, lang)}</small></span>
      {row.token && <StatusPill status={row.token.status} />}<ArrowRight size={16} />
    </Link>)}</div>}
  </div>
}
