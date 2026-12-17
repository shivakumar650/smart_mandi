import { useEffect, useState } from 'react'
import { ArrowRight, Plus, Truck } from 'lucide-react'
import { Link } from 'react-router-dom'
import TokenPass from '../../components/TokenPass.jsx'
import { Alert, OfflineBanner, Spinner, StatusPill } from '../../components/parts.jsx'
import useLive from '../../hooks/useLive.js'
import { formatDateTime, formatHour, formatRupees, useLang } from '../../i18n.jsx'
import { farmerApi, publicApi } from '../../services/api.js'
import { HourBars } from '../public/Landing.jsx'

export default function FarmerHome() {
  const { t, lang, cropName } = useLang()
  const { data, error, offline } = useLive(farmerApi.dashboard)
  const [forecast, setForecast] = useState(null)
  const [rates, setRates] = useState([])
  useEffect(() => {
    publicApi.forecast().then(setForecast).catch(() => {})
    publicApi.rates().then(setRates).catch(() => {})
  }, [])

  if (!data) return error ? <Alert>{error}</Alert> : <Spinner />
  return <div className="stack">
    <OfflineBanner show={offline} />
    <div><p className="muted">{t('home.hello')},</p><h1 className="page-title tight">{data.farmer.name}</h1><p className="muted">{data.farmer.village}, {data.farmer.district}</p></div>
    {data.active.length > 0 ? <section className="stack"><h2>{t('home.active')}</h2>{data.active.map((row) => <TokenPass key={row.id} token={row.token} link={`/farmer/tokens/${row.id}`} />)}</section>
      : data.vehicle_count === 0 ? <section className="empty"><Truck size={28} /><h2>{t('home.noVehicle')}</h2><p>{t('home.noVehicleSub')}</p><Link className="btn primary big" to="/farmer/vehicles">{t('home.addVehicle')}</Link></section>
        : <section className="empty"><Plus size={28} /><h2>{t('home.none')}</h2><p>{t('home.noneSub')}</p><Link className="btn primary big" to="/farmer/new">{t('home.start')}</Link></section>}
    {data.active.length > 0 && <Link className="btn ghost full" to="/farmer/new"><Plus size={16} />{t('home.start')}</Link>}
    {forecast?.hours?.length > 0 && <section className="card"><h2>{t('landing.best')}</h2>{forecast.best_hour != null && <p className="muted">{t('landing.bestHour')} <b>{formatHour(forecast.best_hour, lang)}</b></p>}<HourBars hours={forecast.hours} best={forecast.best_hour} /></section>}
    {rates.length > 0 && <section className="card"><h2>{t('landing.rates')}</h2><small className="muted">{t('landing.perQuintal')}</small><ul className="rate-list">{rates.slice(0, 6).map((rate) => <li key={rate.crop.key}><span>{cropName(rate.crop)}</span><b>{formatRupees(rate.modal_price)}</b></li>)}</ul></section>}
    {data.recent.length > 0 && <section className="stack-small"><h2>{t('home.recent')}</h2>{data.recent.slice(0, 4).map((row) => <Link key={row.id} to={`/farmer/tokens/${row.id}`} className="list-row">
      <span><b>{cropName(row.crop)} · {row.quantity} {t('common.qtl')}</b><small>{formatDateTime(row.created_at, lang)}</small></span>
      {row.token && <StatusPill status={row.token.status} />}<ArrowRight size={16} />
    </Link>)}</section>}
  </div>
}
