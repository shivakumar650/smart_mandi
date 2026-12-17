import { useState } from 'react'
import { ArrowLeft, LoaderCircle } from 'lucide-react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { Alert, Brand } from '../../components/parts.jsx'
import { useAuth } from '../../context/AuthContext.jsx'
import { getErrorMessage } from '../../services/api.js'

export default function OperatorLogin() {
  const { user, loginAdmin } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  if (user?.role === 'admin') return <Navigate to="/operator" replace />

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await loginAdmin(email, password)
      navigate('/operator', { replace: true })
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  return <div className="auth-page">
    <header className="topbar"><Brand /></header>
    <main className="auth-card">
      <h1>Operator sign in</h1>
      <p className="muted">For mandi staff running the gate and the bays.</p>
      <Alert>{error}</Alert>
      <form className="form" onSubmit={submit}>
        <label>Email<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required autoComplete="username" /></label>
        <label>Password<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} required autoComplete="current-password" /></label>
        <button className="btn primary big full" disabled={busy}>{busy && <LoaderCircle className="spin" size={18} />}Sign in</button>
      </form>
      <Link className="back-link" to="/"><ArrowLeft size={14} />Back to home</Link>
    </main>
  </div>
}
