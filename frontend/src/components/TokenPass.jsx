import { useState } from 'react'
import { Check, Copy, MapPin, Printer, Share2, Timer } from 'lucide-react'
import { Link } from 'react-router-dom'
import { formatClock, formatDateTime, useLang } from '../i18n.jsx'
import { QrCode, StatusPill } from './parts.jsx'

function headline(token, t, lang) {
  if (token.status === 'called') return { tone: 'call', text: `${t('token.goBay')} ${token.bay} ${t('token.goBayNow')}` }
  if (token.status === 'unloading') return { tone: 'work', text: t('token.unloadingNow') }
  if (token.status === 'completed') return { tone: 'done', text: `${t('token.done')}${token.actual_duration != null ? ` · ${t('token.took')} ${Math.round(token.actual_duration)} ${t('common.min')}` : ''}` }
  if (token.status === 'booked') return { tone: 'plain', text: `${t('token.booked')} ${formatDateTime(token.booked_for, lang)}` }
  return null
}

export default function TokenPass({ token, cropLine, link, actions }) {
  const { t, lang, cropName } = useLang()
  const [copied, setCopied] = useState(false)
  const trackUrl = `${window.location.origin}/track/${token.public_code}`
  const banner = headline(token, t, lang)
  const live = token.status === 'waiting'

  async function copy() {
    try {
      await navigator.clipboard.writeText(trackUrl)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch { /* The code is printed on the slip, so copying is only a convenience. */ }
  }

  async function share() {
    if (navigator.share) {
      try {
        await navigator.share({ title: `Smart Mandi token ${token.short}`, text: `${t('token.showQr')} ${token.public_code}`, url: trackUrl })
        return
      } catch (error) {
        if (error?.name === 'AbortError') return
      }
    }
    await copy()
  }

  const body = <>
    <header className="slip-top">
      <div>
        <small>{cropLine || `${cropName(token.crop)} · ${token.quantity} ${t('common.qtl')}`}</small>
        <div className="slip-number" aria-label={`Token ${token.short}`}>{token.short}</div>
      </div>
      <StatusPill status={token.status} />
    </header>
    {banner && <div className={`slip-banner ${banner.tone}`}>{banner.text}</div>}
    {live && <div className="slip-stats">
      <div><small>{t('token.position')}</small><b>#{token.position ?? '—'}</b></div>
      <div><small>{t('token.wait')}</small><b>{token.eta ? `${token.eta.low}–${token.eta.high}` : '—'}<em>{token.eta ? ` ${t('common.min')}` : ''}</em></b></div>
      <div><small>{t('token.bay')}</small><b className="bay-name">{token.bay || '—'}</b></div>
    </div>}
    {live && !token.bay && <p className="note"><MapPin size={14} />{t('token.noBay')}</p>}
    {live && token.eta?.start_at && <p className="note"><Timer size={14} />{t('token.starts')} {formatClock(token.eta.start_at, lang)}</p>}
    {live && token.no_show_count > 0 && <div className="missed-guidance"><b>{t('token.missedTitle')}</b><p>{t('token.missed')}</p></div>}
  </>

  return <article className={`slip ${token.status === 'called' ? 'pulse' : ''}`}>
    {link ? <Link to={link} className="slip-link">{body}</Link> : body}
    {!link && <>
      <div className="perforation" aria-hidden="true" />
      <footer className="slip-foot">
        <QrCode value={trackUrl} />
        <div>
          <p>{t('token.showQr')}</p>
          <small>{t('token.code')}</small>
          <div className="code">{token.public_code}</div>
          <div className="slip-tools no-print">
            <button type="button" onClick={copy}>{copied ? <Check size={14} /> : <Copy size={14} />}{copied ? t('token.shared') : t('token.share')}</button>
            <button type="button" onClick={share}><Share2 size={14} />{t('token.shareFamily')}</button>
            <button type="button" onClick={() => window.print()}><Printer size={14} />{t('token.print')}</button>
          </div>
        </div>
      </footer>
      {actions}
    </>}
    {token.status === 'no_show' && <div className="missed-guidance">
      <b>{t('token.closedMissedTitle')}</b>
      <p>{t('token.closedMissed')}</p>
      <Link to="/farmer/new" className="btn ghost">{t('token.newArrivalAfterMiss')}</Link>
    </div>}
  </article>
}
