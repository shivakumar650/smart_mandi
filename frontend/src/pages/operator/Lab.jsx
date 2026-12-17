import { useState } from 'react'
import { FlaskConical, LoaderCircle } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Alert } from '../../components/parts.jsx'
import { adminApi, getErrorMessage } from '../../services/api.js'

const FIFO = '#eb6834'
const FAIR = '#2a78d6'
const METRICS = [['avg_wait', 'Average wait'], ['p90_wait', '90th percentile wait'], ['max_wait', 'Longest wait'], ['avg_perishable_wait', 'Perishable crop wait']]

function Result({ result }) {
  const chart = METRICS.map(([key, label]) => ({ label, FIFO: result.fifo[key], Fairness: result.fairness[key] }))
  const change = (key) => {
    const before = result.fifo[key]
    return before ? Math.round(((result.fairness[key] - before) / before) * 100) : 0
  }
  const rows = [...METRICS.map(([key, label]) => [label, `${result.fifo[key]} min`, `${result.fairness[key]} min`, change(key)]), ['Crops past spoilage limit', result.fifo.over_spoilage_limit, result.fairness.over_spoilage_limit, change('over_spoilage_limit')]]
  return <>
    <section className="op-panel pad"><h3>Same arrivals, two policies</h3><p className="muted small">{result.vehicles} vehicles over {result.hours} hours on {result.bays} bays. Minutes.</p>
      <div className="chart"><ResponsiveContainer width="100%" height={280}><BarChart data={chart} barGap={2} margin={{ top: 8, right: 8, left: -14, bottom: 0 }}><CartesianGrid stroke="#e6dfd1" vertical={false} /><XAxis dataKey="label" stroke="#6b6256" fontSize={12} tickLine={false} axisLine={false} /><YAxis stroke="#6b6256" fontSize={12} tickLine={false} axisLine={false} /><Tooltip cursor={{ fill: 'rgba(0,0,0,.04)' }} /><Legend iconType="circle" /><Bar dataKey="FIFO" fill={FIFO} radius={[4, 4, 0, 0]} maxBarSize={34} /><Bar dataKey="Fairness" fill={FAIR} radius={[4, 4, 0, 0]} maxBarSize={34} /></BarChart></ResponsiveContainer></div></section>
    <section className="op-panel"><div className="table-wrap"><table className="q-table"><thead><tr><th>Measure</th><th>FIFO</th><th>Fairness engine</th><th>Change</th></tr></thead><tbody>{rows.map(([label, fifo, fair, delta]) => <tr key={label}><td><b>{label}</b></td><td>{fifo}</td><td>{fair}</td><td className={delta < 0 ? 'good-text' : delta > 0 ? 'warn-text' : ''}>{delta > 0 ? '+' : ''}{delta}%</td></tr>)}</tbody></table></div></section>
  </>
}

export default function Lab() {
  const [form, setForm] = useState({ vehicles: 90, hours: 8, seed: 7, perishable_high: 40, small_load: 10 })
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const field = (key, label, props) => <label>{label}<input type="number" value={form[key]} onChange={(event) => setForm({ ...form, [key]: event.target.value })} {...props} /></label>

  async function run(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      setResult(await adminApi.simulate({ vehicles: Number(form.vehicles), hours: Number(form.hours), seed: Number(form.seed), weights: { perishable_high: Number(form.perishable_high), small_load: Number(form.small_load) } }))
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  return <div className="op-page">
    <header className="op-head"><div><h1>Scheduler Lab</h1><p className="muted">Replays one synthetic day through plain first-come-first-served and the fairness engine, using your bays. It never touches the live queue. Results are simulations, not field measurements.</p></div></header>
    <Alert>{error}</Alert>
    <form className="op-panel pad lab-form" onSubmit={run}>
      {field('vehicles', 'Vehicles', { min: 5, max: 400 })}
      {field('hours', 'Arrival window (hours)', { min: 1, max: 16 })}
      {field('seed', 'Random seed', { min: 0 })}
      {field('perishable_high', 'Perishable head start', { min: 0, max: 240 })}
      {field('small_load', 'Small-load head start', { min: 0, max: 120 })}
      <button className="btn primary" disabled={busy}>{busy ? <LoaderCircle className="spin" size={16} /> : <FlaskConical size={16} />}Run simulation</button>
    </form>
    {result && <Result result={result} />}
  </div>
}
