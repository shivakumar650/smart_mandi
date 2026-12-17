import { useState } from 'react'
import { LoaderCircle, Sparkles } from 'lucide-react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { Alert, Brand, LangToggle } from '../../components/parts.jsx'
import { useAuth } from '../../context/AuthContext.jsx'
import { useLang } from '../../i18n.jsx'
import { getErrorMessage } from '../../services/api.js'

export default function FarmerAuth({ mode }) {
  const { user, login, register, loginDemo } = useAuth()
  const { t } = useLang()
  const navigate = useNavigate()
  const [form, setForm] = useState({ name: '', mobile: '', password: '', village: '', district: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const registering = mode === 'register'
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value })

  if (user?.role === 'farmer') return <Navigate to="/farmer" replace />
  if (user?.role === 'admin') return <Navigate to="/operator" replace />

  async function run(action) {
    setBusy(true)
    setError('')
    try {
      await action()
      navigate('/farmer', { replace: true })
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  return <div className="auth-page">
    <header className="topbar"><Brand /><LangToggle /></header>
    <main className="auth-card">
      <h1>{registering ? t('auth.register') : t('auth.welcome')}</h1>
      <p className="muted">{t('auth.sub')}</p>
      <Alert>{error}</Alert>
      <form className="form" onSubmit={(event) => { event.preventDefault(); run(() => (registering ? register(form) : login(form.mobile, form.password))) }}>
        {registering && <label>{t('auth.name')}<input value={form.name} onChange={set('name')} required minLength={2} autoComplete="name" /></label>}
        <label>{t('auth.mobile')}<input value={form.mobile} onChange={set('mobile')} required inputMode="tel" pattern="\+?[0-9]{8,15}" autoComplete="tel" /></label>
        <label>{t('auth.password')}<input type="password" value={form.password} onChange={set('password')} required minLength={registering ? 8 : 1} autoComplete={registering ? 'new-password' : 'current-password'} /></label>
        {registering && <div className="two-col"><label>{t('auth.village')}<input value={form.village} onChange={set('village')} required /></label><label>{t('auth.district')}<input value={form.district} onChange={set('district')} required /></label></div>}
        <button className="btn primary big full" disabled={busy}>{busy && <LoaderCircle className="spin" size={18} />}{registering ? t('auth.register') : t('auth.login')}</button>
      </form>
      {!registering && <button type="button" className="btn ghost full" disabled={busy} onClick={() => run(loginDemo)}><Sparkles size={16} />{t('auth.demo')}</button>}
      <p className="auth-switch">{registering ? t('auth.haveAccount') : t('auth.noAccount')} <Link to={registering ? '/farmer/login' : '/farmer/register'}>{registering ? t('auth.login') : t('auth.register')}</Link></p>
    </main>
  </div>
}
