import { CalendarClock } from 'lucide-react'
import { useLang } from '../i18n.jsx'
import { Alert } from './parts.jsx'

export default function ArrivalConfirmation({ arrival, busy, error, onCancel, onConfirm }) {
  const { t } = useLang()

  return <div className="dialog-back" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) onCancel() }}>
    <section className="dialog arrival-dialog" role="dialog" aria-modal="true" aria-labelledby="arrival-confirm-title">
      <div className="arrival-dialog-icon"><CalendarClock size={22} /></div>
      <h2 id="arrival-confirm-title">{t('new.confirmTitle')}</h2>
      <p className="muted">{t('new.confirmMessage')}</p>
      <div className="arrival-time">{arrival}</div>
      <Alert>{error}</Alert>
      <div className="form-nav">
        <button type="button" className="btn ghost" onClick={onCancel} disabled={busy}>{t('common.back')}</button>
        <button type="button" className="btn primary big" onClick={onConfirm} disabled={busy}>
          {busy ? t('new.getting') : t('new.confirmAction')}
        </button>
      </div>
    </section>
  </div>
}
