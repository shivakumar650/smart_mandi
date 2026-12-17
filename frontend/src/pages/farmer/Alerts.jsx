import { useEffect, useState } from 'react'
import { BellRing } from 'lucide-react'
import { Alert, Spinner } from '../../components/parts.jsx'
import { formatDateTime, useLang } from '../../i18n.jsx'
import { farmerApi, getErrorMessage } from '../../services/api.js'

export default function Alerts() {
  const { t, lang } = useLang()
  const [rows, setRows] = useState(null)
  const [preferences, setPreferences] = useState(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    Promise.all([farmerApi.notifications(), farmerApi.notificationPreferences()])
      .then(([data, savedPreferences]) => {
        setRows(data)
        setPreferences(savedPreferences)
        return farmerApi.readNotifications()
      })
      .catch((requestError) => setError(getErrorMessage(requestError)))
  }, [])
  async function setWhatsAppEnabled(enabled) {
    setSaving(true)
    setError('')
    try {
      setPreferences(await farmerApi.saveNotificationPreferences({ enabled }))
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }
  if (!rows) return error ? <Alert>{error}</Alert> : <Spinner />
  return <div className="stack">
    <h1 className="page-title tight">{t('notif.title')}</h1>
    <section className="card">
      <h2>{t('notif.whatsappTitle')}</h2>
      <p className="muted">{t('notif.whatsappHelp')}</p>
      {preferences?.mobile_suffix
        ? <label className="whatsapp-toggle">
            <input
              type="checkbox"
              checked={preferences.enabled}
              disabled={saving || (!preferences.available && !preferences.enabled)}
              onChange={(event) => setWhatsAppEnabled(event.target.checked)}
            />
            <span>{t('notif.whatsappOptIn', { suffix: preferences.mobile_suffix })}</span>
          </label>
        : <p className="muted">{t('notif.whatsappNoMobile')}</p>}
      {!preferences?.available && <p className="muted">{t('notif.whatsappUnavailable')}</p>}
      {error && <Alert>{error}</Alert>}
    </section>
    {rows.length === 0 ? <p className="empty">{t('notif.empty')}</p> : <div className="stack-small">{rows.map((row) => <div key={row.id} className={`list-row ${row.read ? '' : 'unread'}`}><BellRing size={18} /><span><b>{t(`notif.${row.kind}`, { ...row.params, token: row.params.token?.slice(-4) })}</b><small>{formatDateTime(row.at, lang)}{preferences?.enabled && row.whatsapp_status !== 'skipped' ? ` · ${t(`notif.whatsappStatus.${row.whatsapp_status}`)}` : ''}</small></span></div>)}</div>}
  </div>
}
