import { useEffect, useRef, useState } from 'react'
import { Maximize, Volume2, VolumeX } from 'lucide-react'
import { Link } from 'react-router-dom'
import { LangToggle } from '../../components/parts.jsx'
import useLive from '../../hooks/useLive.js'
import { formatClock, formatRupees, useLang } from '../../i18n.jsx'
import { publicApi } from '../../services/api.js'

function announce(token, bay, voice) {
  if (!('speechSynthesis' in window)) return
  const number = String(Number(token))
  for (const [text, language] of [[voice.hi(number, bay), 'hi-IN'], [voice.en(number, bay), 'en-IN']]) {
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = language
    utterance.rate = 0.9
    window.speechSynthesis.speak(utterance)
  }
}

function BayTile({ bay }) {
  const { t, cropName } = useLang()
  const called = bay.token?.status === 'called'
  return <article className={`bay-tile ${called ? 'called' : ''} ${bay.status === 'maintenance' ? 'closed' : ''}`}>
    <header>{bay.name}</header>
    {bay.token ? <>
      <div className="led big">{bay.token.short}</div>
      <footer><b>{called ? t('board.called') : t('board.unloading')}</b><span>{cropName(bay.token.crop)}</span></footer>
    </> : <div className="bay-empty">{bay.status === 'maintenance' ? t('board.maintenance') : t('board.free')}</div>}
  </article>
}

export default function Board() {
  const { t, lang, cropName } = useLang()
  const { data: board, error, offline } = useLive(publicApi.board)
  const [voice, setVoice] = useState(false)
  const [now, setNow] = useState(() => Date.now())
  const announced = useRef(null)

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 15000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    if (!board) return
    const called = board.bays.filter((bay) => bay.token?.status === 'called')
    const seen = announced.current
    announced.current = new Set(called.map((bay) => bay.token.short))
    if (!voice || seen === null) return
    for (const bay of called) {
      if (!seen.has(bay.token.short)) {
        announce(bay.token.short, bay.name, { hi: (n, name) => `टोकन ${n}, कृपया ${name} पर जाएं`, en: (n, name) => `Token ${n}, please go to ${name}` })
      }
    }
  }, [board, voice])

  return <div className="board">
    <header className="board-head">
      <div><Link to="/" className="board-title">{board?.mandi_name || t('brand')}</Link><span className={`live-dot ${offline ? 'off' : ''}`} /></div>
      <div className="board-clock">{formatClock(now, lang)}</div>
      <div className="board-tools">
        <button type="button" onClick={() => setVoice((value) => !value)} className={voice ? 'on' : ''}>{voice ? <Volume2 size={18} /> : <VolumeX size={18} />}{voice ? t('board.voiceOn') : t('board.voiceOff')}</button>
        <button type="button" aria-label="Full screen" onClick={() => document.documentElement.requestFullscreen?.()}><Maximize size={18} /></button>
        <LangToggle />
      </div>
    </header>
    {!board && <p className="board-idle">{error || t('common.loading')}</p>}
    <main className="board-main">
      <section className="board-bays"><h2>{t('board.bays')}</h2><div className="bay-grid">{board?.bays.map((bay) => <BayTile key={bay.id} bay={bay} />)}</div></section>
      <section className="board-next">
        <h2>{t('board.next')}<span>{board?.waiting_total ?? 0} {t('board.waiting')}</span></h2>
        {board?.next.length ? <ol>{board.next.map((row) => <li key={row.short}>
          <span className="led">{row.short}</span>
          <span className="next-crop">{cropName(row.crop)}<small>{row.bay || '—'}</small></span>
          <b>{row.wait ? `${row.wait.minutes}′` : '—'}</b>
        </li>)}</ol> : <p className="board-idle">{t('board.empty')}</p>}
      </section>
    </main>
    <footer className="board-foot">
      {board?.rates?.length > 0 && <div className="ticker"><div className="ticker-track">{[...board.rates, ...board.rates].map((rate, index) => <span key={`${rate.crop.key}-${index}`}>{cropName(rate.crop)} <b>{formatRupees(rate.modal_price)}</b></span>)}</div></div>}
      {board && <p>{t('board.fair', { n: Math.round(board.fairness_bound) })}{board.demo && <span className="demo-chip">{t('board.demo')}</span>}</p>}
    </footer>
  </div>
}
