import { useEffect, useState } from 'react'
import { ArrowRight, Camera, MonitorPlay, Search, Ticket, Timer } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { Brand, LangToggle } from '../../components/parts.jsx'
import useLive from '../../hooks/useLive.js'
import { formatHour, formatRupees, useLang } from '../../i18n.jsx'
import { publicApi } from '../../services/api.js'

function LiveCard({ board, error }) {
  const { t, cropName } = useLang()
  const serving = board?.bays.filter((bay) => bay.token) ?? []
  return <aside className="gate-card" aria-label={t('landing.live')}>
    <div className="gate-card-head"><span className="live-dot" />{t('landing.live')}{board?.demo && <span className="demo-chip">{t('board.demo')}</span>}</div>
    <div className="gate-count"><b>{board ? board.waiting_total : '–'}</b><span>{t('landing.waiting')}</span></div>
    <h3>{t('landing.serving')}</h3>
    {serving.length ? <ul className="gate-list">{serving.slice(0, 4).map((bay) => <li key={bay.id}><span className="led">{bay.token.short}</span><span>{bay.name}</span><small>{cropName(bay.token.crop)}</small></li>)}</ul> : <p>{board ? t('landing.idle') : error || t('common.loading')}</p>}
    <Link to="/board" className="gate-more"><MonitorPlay size={15} />{t('landing.board')}</Link>
  </aside>
}

export default function Landing() {
  const { t, lang, cropName } = useLang()
  const navigate = useNavigate()
  const [code, setCode] = useState('')
  const [forecast, setForecast] = useState(null)
  const { data: board, error } = useLive(publicApi.board)

  useEffect(() => { publicApi.forecast().then(setForecast).catch(() => {}) }, [])

  const steps = [[Camera, 'landing.step1', 'landing.step1b'], [Ticket, 'landing.step2', 'landing.step2b'], [Timer, 'landing.step3', 'landing.step3b']]
  return <div className="landing">
    <header className="topbar"><Brand /><div className="topbar-side"><LangToggle /><Link className="btn ghost small" to="/operator">{t('landing.operatorLogin')}</Link></div></header>
    <section className="hero">
      <div className="hero-copy">
        <p className="eyebrow">{t('landing.eyebrow')}</p>
        <h1>{t('landing.title')}</h1>
        <p className="lead">{t('landing.sub')}</p>
        <div className="hero-actions"><Link className="btn primary big" to="/farmer">{t('landing.farmer')}<ArrowRight size={18} /></Link><Link className="btn ghost big" to="/board">{t('landing.board')}</Link></div>
        <form className="track-form" onSubmit={(event) => { event.preventDefault(); if (code.trim()) navigate(`/track/${code.trim().toUpperCase()}`) }}>
          <label htmlFor="track-code">{t('landing.track')}</label>
          <div><input id="track-code" value={code} onChange={(event) => setCode(event.target.value)} maxLength={12} placeholder="A7KP3M" autoCapitalize="characters" autoComplete="off" /><button className="btn dark"><Search size={16} />{t('landing.trackGo')}</button></div>
          <small>{t('landing.trackHint')}</small>
        </form>
      </div>
      <LiveCard board={board} error={error} />
    </section>
    <section className="steps">{steps.map(([Icon, title, body], index) => <article key={title}><span className="step-index">{index + 1}</span><Icon size={22} /><h3>{t(title)}</h3><p>{t(body)}</p></article>)}</section>
    <section className="fair-band">
      <div><h2>{t('landing.fairTitle')}</h2><p>{t('landing.fairSub')}</p></div>
      <div className="formula" aria-label="Priority formula">
        <div><b>+1</b><span>{t('fair.waiting_time')}</span></div>
        <div><b>+40</b><span>{t('fair.perishable_high')}</span></div>
        <div><b>+10</b><span>{t('fair.moisture_risk')}</span></div>
        <div><b>+10</b><span>{t('fair.small_load')}</span></div>
      </div>
    </section>
    <section className="info-grid">
      {board?.rates?.length > 0 && <article className="card"><h2>{t('landing.rates')}</h2><small>{t('landing.perQuintal')}</small><ul className="rate-list">{board.rates.slice(0, 8).map((rate) => <li key={rate.crop.key}><span>{cropName(rate.crop)}</span><b>{formatRupees(rate.modal_price)}</b></li>)}</ul></article>}
      {forecast?.hours?.length > 0 && <article className="card"><h2>{t('landing.best')}</h2>{forecast.best_hour != null && <p className="lead-small">{t('landing.bestHour')} <b>{formatHour(forecast.best_hour, lang)}</b></p>}<HourBars hours={forecast.hours} best={forecast.best_hour} /></article>}
    </section>
    <footer className="site-foot"><Brand /><Link to="/board">{t('landing.board')}</Link><Link to="/operator">{t('landing.operator')}</Link></footer>
  </div>
}

export function HourBars({ hours, best }) {
  const { lang, t } = useLang()
  const peak = Math.max(...hours.map((row) => row.expected_wait ?? 0), 1)
  return <div className="hour-bars" role="img" aria-label={t('landing.best')}>{hours.map((row) => <div key={row.hour} className={row.hour === best ? 'best' : ''} title={row.expected_wait != null ? `${formatHour(row.hour, lang)}: ${row.expected_wait} ${t('common.min')}` : formatHour(row.hour, lang)}>
    <i style={{ height: `${Math.max(((row.expected_wait ?? 0) / peak) * 100, row.expected_wait != null ? 4 : 0)}%` }} />
    <span>{row.hour % 3 === 0 ? formatHour(row.hour, lang) : ''}</span>
  </div>)}</div>
}
