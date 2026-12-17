import { useEffect, useRef, useState } from 'react'
import { Languages, LoaderCircle, Sprout, WifiOff } from 'lucide-react'
import { Link } from 'react-router-dom'
import QRCode from 'qrcode'
import { formatDateTime, useLang } from '../i18n.jsx'

export function Brand({ to = '/' }) {
  const { t } = useLang()
  return <Link to={to} className="brand"><span className="brand-mark"><Sprout size={18} /></span>{t('brand')}</Link>
}

export function LangToggle() {
  const { t, toggle } = useLang()
  return <button type="button" className="lang-toggle" onClick={toggle}><Languages size={16} />{t('lang.toggle')}</button>
}

export function Spinner({ label }) {
  return <div className="loading" role="status"><LoaderCircle className="spin" size={20} />{label}</div>
}

export function Alert({ children, tone = 'bad' }) {
  return children ? <div className={`alert ${tone}`} role="alert">{children}</div> : null
}

export function OfflineBanner({ show }) {
  const { t } = useLang()
  return show ? <div className="offline-banner"><WifiOff size={15} />{t('common.offline')}</div> : null
}

export function StatusPill({ status }) {
  const { t } = useLang()
  return <span className={`pill s-${status}`}>{t(`status.${status}`)}</span>
}

export function QrCode({ value, size = 132 }) {
  const canvas = useRef(null)
  useEffect(() => {
    if (canvas.current) QRCode.toCanvas(canvas.current, value, { width: size, margin: 1, color: { dark: '#1f1b16', light: '#ffffff' } }).catch(() => {})
  }, [value, size])
  return <canvas ref={canvas} className="qr" aria-label="QR code for this token" />
}

export function Stepper({ steps, current }) {
  return <ol className="stepper">{steps.map((step, index) => <li key={step} className={index === current ? 'on' : index < current ? 'done' : ''}><span>{index + 1}</span>{step}</li>)}</ol>
}

export function FairnessBreakdown({ token, bound, needsReview }) {
  const { t } = useLang()
  const parts = token.breakdown || []
  if (!parts.length) return null
  const largest = Math.max(...parts.map((part) => Math.abs(part.minutes)), 1)
  return <section className="card">
    <h3>{t('fair.title')}</h3>
    <ul className="breakdown">
      {parts.map((part) => <li key={part.key}>
        <span>{t(`fair.${part.key}`)}</span>
        <span className="breakdown-bar"><i className={part.minutes < 0 ? 'negative' : ''} style={{ width: `${(Math.abs(part.minutes) / largest) * 100}%` }} /></span>
        <b>{part.minutes > 0 ? '+' : ''}{Math.round(part.minutes)}</b>
      </li>)}
    </ul>
    <div className="breakdown-total"><span>{t('fair.total')}</span><b>{Math.round(token.score ?? 0)} {t('fair.points')}</b></div>
    {needsReview && <p className="note">{t('fair.reviewNote')}</p>}
    {bound != null && <p className="promise">{t('fair.promise', { n: Math.round(bound) })}</p>}
  </section>
}

export function Timeline({ events }) {
  const { t, lang } = useLang()
  if (!events?.length) return null
  return <section className="card">
    <h3>{t('time.title')}</h3>
    <ol className="timeline">{events.map((event, index) => <li key={`${event.kind}-${index}`}>
      <b>{t(`event.${event.kind}`)}{event.detail?.bay ? ` · ${event.detail.bay}` : ''}</b>
      {event.detail?.reason && event.kind === 'boosted' && <small>{event.detail.reason}</small>}
      <time>{formatDateTime(event.at, lang)}</time>
    </li>)}</ol>
  </section>
}

export function Countdown({ to, render }) {
  const [, tick] = useState(0)
  useEffect(() => {
    const timer = window.setInterval(() => tick((value) => value + 1), 30000)
    return () => window.clearInterval(timer)
  }, [])
  return render(Math.max(Math.round((new Date(to) - Date.now()) / 60000), 0))
}
