import { useEffect, useState } from 'react'
import { Save } from 'lucide-react'
import { Alert, Spinner } from '../../components/parts.jsx'
import { adminApi, getErrorMessage } from '../../services/api.js'

const WEIGHTS = [
  ['perishable_high', 'Highly perishable head start', 'minutes'],
  ['perishable_medium', 'Perishable head start', 'minutes'],
  ['moisture_risk', 'Damp crop head start', 'minutes'],
  ['small_load', 'Small load head start', 'minutes'],
  ['rejoin_penalty', 'Missed call penalty', 'minutes'],
  ['moisture_threshold', 'Damp above', '% moisture'],
  ['small_load_quintals', 'Small load up to', 'quintals'],
]

export default function Settings() {
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  useEffect(() => { adminApi.settings().then(setForm).catch((requestError) => setError(getErrorMessage(requestError))) }, [])
  if (!form) return error ? <Alert>{error}</Alert> : <Spinner />
  const set = (key, numeric) => (event) => setForm({ ...form, [key]: numeric ? Number(event.target.value) : event.target.value })
  const weight = (key) => (event) => setForm({ ...form, weights: { ...form.weights, [key]: Number(event.target.value) } })
  const bound = form.weights.perishable_high + form.weights.moisture_risk + form.weights.small_load

  async function save(event) {
    event.preventDefault()
    setError('')
    setSaved('')
    try {
      const { fairness_bound: _ignored, ...payload } = form
      setForm(await adminApi.saveSettings(payload))
      setSaved('Saved. The queue has been re-planned with the new rules.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  return <form className="op-page narrow" onSubmit={save}>
    <header className="op-head"><div><h1>Settings</h1><p className="muted">These rules decide who goes next, so changes apply to everyone at once.</p></div><button className="btn primary"><Save size={15} />Save</button></header>
    <Alert>{error}</Alert><Alert tone="good">{saved}</Alert>
    <section className="op-panel pad form">
      <h3>Mandi</h3>
      <label>Mandi name<input value={form.mandi_name} onChange={set('mandi_name')} required /></label>
      <div className="two-col"><label>Opens at (hour)<input type="number" min="0" max="23" value={form.open_hour} onChange={set('open_hour', true)} /></label><label>Closes at (hour)<input type="number" min="1" max="24" value={form.close_hour} onChange={set('close_hour', true)} /></label></div>
      <div className="two-col"><label>Bookings per hour<input type="number" min="1" value={form.slot_capacity_per_hour} onChange={set('slot_capacity_per_hour', true)} /></label><label>Grace after a call (minutes)<input type="number" min="1" value={form.grace_minutes} onChange={set('grace_minutes', true)} /></label></div>
      <label className="check"><input type="checkbox" checked={form.auto_dispatch} onChange={(event) => setForm({ ...form, auto_dispatch: event.target.checked })} />Call the next vehicle automatically when a bay frees up</label>
    </section>
    <section className="op-panel pad form">
      <h3>Fairness rules</h3>
      <p className="promise">With these values, no vehicle can overtake one that arrived more than <b>{bound} minutes</b> earlier.</p>
      <div className="two-col">{WEIGHTS.map(([key, label, unit]) => <label key={key}>{label} <small>({unit})</small><input type="number" min="0" step="any" value={form.weights[key]} onChange={weight(key)} /></label>)}</div>
    </section>
  </form>
}
