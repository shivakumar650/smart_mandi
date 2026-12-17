import { useEffect, useState } from 'react'
import { Plus, Wrench } from 'lucide-react'
import { Alert, Spinner } from '../../components/parts.jsx'
import { adminApi, getErrorMessage } from '../../services/api.js'

const GROUPS = [['*', 'All crops'], ['grain', 'Grains'], ['oilseed', 'Oilseeds'], ['pulse', 'Pulses'], ['vegetable', 'Vegetables'], ['fruit', 'Fruit'], ['fibre', 'Fibre'], ['cash', 'Cash crops']]
const BLANK = { id: null, bay_name: '', supported_crop_types: ['*'], max_capacity: 300 }

export default function Bays() {
  const [rows, setRows] = useState(null)
  const [form, setForm] = useState(BLANK)
  const [error, setError] = useState('')
  const load = () => adminApi.bays().then(setRows).catch((requestError) => setError(getErrorMessage(requestError)))
  useEffect(() => { load() }, [])

  function toggleGroup(key) {
    const current = form.supported_crop_types
    if (key === '*') return setForm({ ...form, supported_crop_types: ['*'] })
    const without = current.filter((item) => item !== '*')
    const next = without.includes(key) ? without.filter((item) => item !== key) : [...without, key]
    return setForm({ ...form, supported_crop_types: next.length ? next : ['*'] })
  }

  async function run(action) {
    setError('')
    try {
      await action()
      await load()
      return true
    } catch (requestError) {
      setError(getErrorMessage(requestError))
      return false
    }
  }

  async function save(event) {
    event.preventDefault()
    const payload = { bay_name: form.bay_name, supported_crop_types: form.supported_crop_types, max_capacity: Number(form.max_capacity) }
    if (await run(() => (form.id ? adminApi.updateBay(form.id, payload) : adminApi.createBay(payload)))) setForm(BLANK)
  }

  return <div className="op-page">
    <header className="op-head"><div><h1>Bays</h1><p className="muted">Each bay takes only the crop groups and load size you allow here. Changes re-plan the queue at once.</p></div></header>
    <Alert>{error}</Alert>
    <div className="two-pane">
      <section className="op-panel">{!rows ? <Spinner /> : <div className="table-wrap"><table className="q-table"><thead><tr><th>Bay</th><th>Accepts</th><th>Max load</th><th>State</th><th aria-label="Actions" /></tr></thead><tbody>{rows.map((bay) => <tr key={bay.id}>
        <td><b>{bay.name}</b></td>
        <td>{bay.supported.map((key) => GROUPS.find(([value]) => value === key)?.[1] || key).join(', ')}</td>
        <td>{bay.max_capacity} qtl</td>
        <td>{bay.status === 'maintenance' ? 'Maintenance' : bay.busy ? 'In use' : 'Free'}</td>
        <td className="q-actions">
          <button className="btn ghost small" onClick={() => setForm({ id: bay.id, bay_name: bay.name, supported_crop_types: bay.supported, max_capacity: bay.max_capacity })}>Edit</button>
          <button className="btn ghost small" disabled={bay.busy} onClick={() => run(() => adminApi.bayStatus(bay.id, bay.status === 'maintenance' ? 'available' : 'maintenance'))}><Wrench size={13} />{bay.status === 'maintenance' ? 'Reopen' : 'Close'}</button>
        </td>
      </tr>)}</tbody></table></div>}</section>
      <section className="op-panel pad">
        <h3>{form.id ? 'Edit bay' : 'Add a bay'}</h3>
        <form className="form" onSubmit={save}>
          <label>Name<input value={form.bay_name} onChange={(event) => setForm({ ...form, bay_name: event.target.value })} required minLength={2} maxLength={80} /></label>
          <label>Max load (quintals)<input type="number" min="1" value={form.max_capacity} onChange={(event) => setForm({ ...form, max_capacity: event.target.value })} required /></label>
          <fieldset><legend>Accepts</legend><div className="chip-set">{GROUPS.map(([key, label]) => <button type="button" key={key} className={form.supported_crop_types.includes(key) ? 'on' : ''} onClick={() => toggleGroup(key)}>{label}</button>)}</div></fieldset>
          <div className="form-nav">{form.id && <button type="button" className="btn ghost" onClick={() => setForm(BLANK)}>Cancel</button>}<button className="btn primary"><Plus size={15} />{form.id ? 'Save bay' : 'Add bay'}</button></div>
        </form>
      </section>
    </div>
  </div>
}
