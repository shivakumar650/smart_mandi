import { useEffect, useState } from 'react'
import { Save } from 'lucide-react'
import { Alert, Spinner } from '../../components/parts.jsx'
import { adminApi, getErrorMessage } from '../../services/api.js'

export default function Rates() {
  const [crops, setCrops] = useState(null)
  const [values, setValues] = useState({})
  const [asOf, setAsOf] = useState({})
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')

  useEffect(() => {
    adminApi.rates().then((data) => {
      setCrops(data.crops)
      setValues(Object.fromEntries(data.rates.map((rate) => [rate.crop.key, { min_price: rate.min_price, modal_price: rate.modal_price, max_price: rate.max_price }])))
      setAsOf(Object.fromEntries(data.rates.map((rate) => [rate.crop.key, rate.as_of])))
    }).catch((requestError) => setError(getErrorMessage(requestError)))
  }, [])

  const update = (crop, field) => (event) => setValues({ ...values, [crop]: { ...values[crop], [field]: event.target.value } })

  async function save() {
    setError('')
    setSaved('')
    const entries = Object.entries(values).filter(([, row]) => row.min_price && row.modal_price && row.max_price)
      .map(([crop_key, row]) => ({ crop_key, min_price: Number(row.min_price), modal_price: Number(row.modal_price), max_price: Number(row.max_price) }))
    try {
      await adminApi.postRates(entries)
      setSaved(`Posted ${entries.length} rates for today. The gate board and farmer apps now show them.`)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  return <div className="op-page narrow">
    <header className="op-head"><div><h1>Daily rates</h1><p className="muted">Rupees per quintal. Farmers see these on the gate board and as an estimate on their token.</p></div><button className="btn primary" onClick={save}><Save size={15} />Post rates</button></header>
    <Alert>{error}</Alert><Alert tone="good">{saved}</Alert>
    <section className="op-panel">{!crops ? <Spinner /> : <div className="table-wrap"><table className="q-table"><thead><tr><th>Crop</th><th>Min</th><th>Modal</th><th>Max</th><th>Last posted</th></tr></thead><tbody>{crops.map((crop) => <tr key={crop.key}>
      <td><b>{crop.name}</b></td>
      {['min_price', 'modal_price', 'max_price'].map((field) => <td key={field}><input className="cell-input" type="number" min="1" aria-label={`${crop.name} ${field.replace('_price', '')} price`} value={values[crop.key]?.[field] ?? ''} onChange={update(crop.key, field)} /></td>)}
      <td className="muted">{asOf[crop.key] || '—'}</td>
    </tr>)}</tbody></table></div>}</section>
  </div>
}
