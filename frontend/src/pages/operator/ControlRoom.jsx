import { useState } from 'react'
import { ArrowUpRight, Ban, CircleAlert, Clock, Flag, LoaderCircle, PhoneMissed, Play, Square, Trash2, Truck, Zap } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Alert, OfflineBanner, Spinner } from '../../components/parts.jsx'
import useLive from '../../hooks/useLive.js'
import { formatClock } from '../../i18n.jsx'
import { adminApi, getErrorMessage } from '../../services/api.js'

const STATUS_LABEL = { called: 'Called', unloading: 'Unloading' }
const REASON_LABELS = { waiting_time: 'Waited', perishable_high: 'Very perishable', perishable_medium: 'Perishable', moisture_risk: 'Damp', small_load: 'Small load', operator_boost: 'Boost', missed_call: 'Missed call' }

function Kpi({ label, value, hint }) {
  return <div className="kpi"><small>{label}</small><b>{value}</b>{hint && <span>{hint}</span>}</div>
}

function BayCard({ bay, act, busy }) {
  const token = bay.token
  return <article className={`op-bay ${token ? token.status : bay.status}`}>
    <header><b>{bay.name}</b><small>{bay.status === 'maintenance' ? 'Maintenance' : `${bay.max_capacity} qtl`}</small></header>
    {token ? <>
      <div className="op-bay-token"><span className="token-chip">{token.short}</span><span>{STATUS_LABEL[token.status]}</span></div>
      <p>{token.crop.name} · {token.quantity} qtl<br /><small>{token.farmer} · {token.vehicle}</small></p>
      {token.status === 'unloading' && <div className="op-remaining"><Clock size={13} />about {bay.remaining} min left</div>}
      <div className="op-bay-actions">
        {token.status === 'called' && <><button className="btn primary small" disabled={busy} onClick={() => act(() => adminApi.action(token.id, 'start'))}><Play size={14} />Start</button>
          <button className="btn ghost small" disabled={busy} title="Vehicle did not come" onClick={() => act(() => adminApi.action(token.id, 'missed'))}><PhoneMissed size={14} />Missed</button></>}
        {token.status === 'unloading' && <button className="btn dark small" disabled={busy} onClick={() => act(() => adminApi.action(token.id, 'complete'))}><Square size={14} />Complete</button>}
      </div>
    </> : bay.status === 'maintenance' ? <p className="muted">Closed</p> : <><p className="muted">Free</p><button className="btn ghost small" disabled={busy} onClick={() => act(() => adminApi.callNext(bay.id))}>Call next</button></>}
  </article>
}

function QueueRow({ row, act, busy, onBoost }) {
  const reasons = row.breakdown.filter((part) => part.key !== 'waiting_time')
  return <tr>
    <td className="q-pos">{row.position}</td>
    <td><span className="token-chip">{row.short}</span>{row.is_demo && <small className="demo-tag">sim</small>}</td>
    <td><b>{row.crop.name}</b><small>{row.quantity} qtl{row.moisture != null ? ` · ${row.moisture}% moisture` : ''}</small></td>
    <td>{row.farmer}<small>{row.vehicle}</small></td>
    <td><b>{Math.round(row.score ?? 0)}</b><div className="reason-tags">{reasons.map((part) => <span key={part.key} className={part.minutes < 0 ? 'neg' : ''}>{REASON_LABELS[part.key]} {part.minutes > 0 ? '+' : ''}{Math.round(part.minutes)}</span>)}</div></td>
    <td>{row.bay || <span className="warn-text">No bay fits</span>}<small>{row.eta ? `${row.eta.minutes} min (${row.eta.low}–${row.eta.high})` : '—'}</small></td>
    <td className="q-actions">
      {row.needs_review && <Link className="review-flag" to={`/operator/submissions/${row.submission_id}`}><CircleAlert size={14} />Review crop</Link>}
      <button className="icon-btn" title="Give priority" aria-label={`Give priority to token ${row.short}`} disabled={busy} onClick={() => onBoost(row)}><Zap size={15} /></button>
      <button className="icon-btn" title="Cancel token" aria-label={`Cancel token ${row.short}`} disabled={busy} onClick={() => window.confirm(`Cancel token ${row.short}?`) && act(() => adminApi.action(row.id, 'cancel'))}><Ban size={15} /></button>
      <Link className="icon-btn" title="Open" aria-label={`Open token ${row.short}`} to={`/operator/submissions/${row.submission_id}`}><ArrowUpRight size={15} /></Link>
    </td>
  </tr>
}

function BoostDialog({ row, onClose, act }) {
  const [minutes, setMinutes] = useState(row.breakdown.find((part) => part.key === 'operator_boost')?.minutes ?? 60)
  const [reason, setReason] = useState(row.boost_reason ?? '')
  return <div className="dialog-back" role="dialog" aria-modal="true" aria-label="Give priority"><form className="dialog" onSubmit={(event) => { event.preventDefault(); act(() => adminApi.action(row.id, 'boost', { minutes: Number(minutes), reason })).then(onClose) }}>
    <h3>Give priority to token {row.short}</h3>
    <p className="muted">This steps outside the fairness guarantee, so the reason appears on the token's public history.</p>
    <label>Extra priority (minutes)<input type="number" min="0" max="240" value={minutes} onChange={(event) => setMinutes(event.target.value)} /></label>
    <label>Reason<input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={160} placeholder="e.g. Medical emergency in family" required={Number(minutes) > 0} /></label>
    <div className="form-nav"><button type="button" className="btn ghost" onClick={onClose}>Close</button><button className="btn primary">Save</button></div>
  </form></div>
}

export default function ControlRoom() {
  const { data, error, offline, reload } = useLive(adminApi.control)
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState(false)
  const [boosting, setBoosting] = useState(null)

  async function act(action) {
    setBusy(true)
    setActionError('')
    try {
      await action()
      await reload()
    } catch (requestError) {
      setActionError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  if (!data) return error ? <Alert>{error}</Alert> : <Spinner label="Loading the control room…" />
  const { kpis } = data
  return <div className="op-page">
    <OfflineBanner show={offline} />
    <header className="op-head">
      <div><h1>Control room</h1><p className="muted">Fairness bound: no vehicle can overtake one that arrived more than {Math.round(data.fairness_bound)} min earlier. {data.auto_dispatch ? 'Auto-dispatch is on.' : 'Auto-dispatch is off.'}</p></div>
      {data.demo_tools && <div className="demo-tools">
        <button className="btn ghost small" disabled={busy} onClick={() => act(() => adminApi.rush(8))}>{busy ? <LoaderCircle className="spin" size={14} /> : <Truck size={14} />}{data.autopilot ? 'Add rush (+8)' : 'Start simulation'}</button>
        <button className="btn ghost small" disabled={busy} onClick={() => act(adminApi.clearDemo)}><Trash2 size={14} />{data.autopilot ? 'Stop simulation' : 'Clear simulated'}</button>
      </div>}
    </header>
    <Alert>{error || actionError}</Alert>
    <section className="kpi-row">
      <Kpi label="Waiting now" value={kpis.waiting} hint={kpis.booked ? `${kpis.booked} booked later` : null} />
      <Kpi label="At bays" value={`${kpis.at_bays}/${data.bays.length}`} />
      <Kpi label="Served today" value={kpis.served_today} />
      <Kpi label="Avg wait today" value={kpis.avg_wait_today != null ? `${Math.round(kpis.avg_wait_today)} min` : '—'} />
      <Kpi label="Queue clears by" value={kpis.clears_at ? formatClock(kpis.clears_at, 'en') : '—'} hint={data.calibration.samples >= 5 ? `ETA ×${data.calibration.speed_factor} learned from ${data.calibration.samples} unloads` : null} />
    </section>
    {data.bays.length === 0 ? <section className="empty"><h2>No bays yet</h2><p>Add at least one unloading bay and the queue starts moving.</p><Link className="btn primary" to="/operator/bays">Add a bay</Link></section>
      : <section className="op-bays">{data.bays.map((bay) => <BayCard key={bay.id} bay={bay} act={act} busy={busy} />)}</section>}
    <section className="op-panel">
      <h2>Live queue <small>{data.queue.length}</small></h2>
      {data.queue.length === 0 ? <p className="muted pad">No vehicles waiting.</p> : <div className="table-wrap"><table className="q-table"><thead><tr><th>#</th><th>Token</th><th>Crop</th><th>Farmer</th><th>Priority</th><th>Bay / ETA</th><th aria-label="Actions" /></tr></thead>
        <tbody>{data.queue.map((row) => <QueueRow key={row.id} row={row} act={act} busy={busy} onBoost={setBoosting} />)}</tbody></table></div>}
    </section>
    {data.booked.length > 0 && <section className="op-panel"><h2>Booked arrivals <small>{data.booked.length}</small></h2><ul className="booked-list">{data.booked.map((row) => <li key={row.id}><span className="token-chip">{row.short}</span><span>{row.crop.name} · {row.quantity} qtl · {row.farmer}</span><span className="muted"><Flag size={13} /> {new Date(row.booked_for).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata' })}</span></li>)}</ul></section>}
    {boosting && <BoostDialog row={boosting} onClose={() => setBoosting(null)} act={act} />}
  </div>
}
