import { useEffect, useState } from 'react'
import { Truck } from 'lucide-react'
import { Alert, Spinner } from '../../components/parts.jsx'
import VehiclePlateScanner from '../../components/VehiclePlateScanner.jsx'
import { useLang } from '../../i18n.jsx'
import { farmerApi, getErrorMessage } from '../../services/api.js'

const TYPES = ['Tractor', 'Truck', 'Mini Truck', 'Other']

export default function Vehicles() {
  const { t } = useLang()
  const [rows, setRows] = useState(null)
  const [form, setForm] = useState({ registration_number: '', vehicle_type: 'Tractor', capacity: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const load = () => farmerApi.vehicles().then(setRows).catch((requestError) => setError(getErrorMessage(requestError)))
  useEffect(() => { load() }, [])

  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await farmerApi.createVehicle({ ...form, capacity: Number(form.capacity) })
      setForm({ registration_number: '', vehicle_type: 'Tractor', capacity: '' })
      await load()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  return <div className="stack">
    <h1 className="page-title tight">{t('veh.title')}</h1>
    {!rows ? <Spinner /> : rows.length === 0 ? <p className="muted">{t('veh.empty')}</p> : <div className="stack-small">{rows.map((row) => <div key={row.id} className="list-row"><Truck size={20} /><span><b>{row.registration_number}</b><small>{row.vehicle_type} · {row.capacity} {t('common.qtl')}</small></span></div>)}</div>}
    <section className="card">
      <h3>{t('veh.add')}</h3>
      <Alert>{error}</Alert>
      <form className="form" onSubmit={save}>
        <div className="plate-entry">
          <label htmlFor="vehicle-registration">{t('veh.number')}</label>
          <div className="plate-field">
            <input id="vehicle-registration" value={form.registration_number} onChange={(event) => setForm({ ...form, registration_number: event.target.value.toUpperCase() })} placeholder="HR26 AB 1234" required minLength={3} maxLength={20} />
            <VehiclePlateScanner onDetected={(registration_number) => setForm((current) => ({ ...current, registration_number }))} />
          </div>
          <small>{t('veh.scanHint')}</small>
        </div>
        <div className="two-col">
          <label>{t('veh.type')}<select value={form.vehicle_type} onChange={(event) => setForm({ ...form, vehicle_type: event.target.value })}>{TYPES.map((type) => <option key={type}>{type}</option>)}</select></label>
          <label>{t('veh.capacity')}<input type="number" inputMode="decimal" min="1" value={form.capacity} onChange={(event) => setForm({ ...form, capacity: event.target.value })} required /></label>
        </div>
        <button className="btn primary full" disabled={busy}>{t('veh.save')}</button>
      </form>
    </section>
  </div>
}
