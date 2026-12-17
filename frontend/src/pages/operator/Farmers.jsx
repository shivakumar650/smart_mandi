import { useEffect, useState } from 'react'
import { ArrowLeft, Search } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { Alert, Spinner } from '../../components/parts.jsx'
import { formatDateTime } from '../../i18n.jsx'
import { adminApi, getErrorMessage } from '../../services/api.js'

function Detail({ id }) {
  const [farmer, setFarmer] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { adminApi.farmer(id).then(setFarmer).catch((requestError) => setError(getErrorMessage(requestError))) }, [id])
  if (!farmer) return error ? <Alert>{error}</Alert> : <Spinner />
  return <div className="op-page">
    <Link className="back-link" to="/operator/farmers"><ArrowLeft size={14} />All farmers</Link>
    <header className="op-head"><div><h1>{farmer.name}</h1><p className="muted">{farmer.village}, {farmer.district} · {farmer.mobile}</p></div></header>
    <section className="op-panel pad"><h3>Vehicles</h3><ul className="booked-list">{farmer.vehicles.map((vehicle) => <li key={vehicle.registration}><b>{vehicle.registration}</b><span>{vehicle.type}</span><span className="muted">{vehicle.capacity} qtl</span></li>)}</ul></section>
    <section className="op-panel"><h2>Loads</h2>{farmer.submissions.length === 0 ? <p className="muted pad">No loads yet.</p> : <div className="table-wrap"><table className="q-table"><thead><tr><th>Date</th><th>Crop</th><th>Quantity</th><th>Status</th><th>Grade</th></tr></thead><tbody>{farmer.submissions.map((row) => <tr key={row.id}><td><Link to={`/operator/submissions/${row.id}`}>{formatDateTime(row.created_at, 'en')}</Link></td><td>{row.crop.name}</td><td>{row.quantity} qtl</td><td>{row.status.replace('_', ' ')}</td><td>{row.grade || '—'}</td></tr>)}</tbody></table></div>}</section>
  </div>
}

export default function Farmers() {
  const { farmerId } = useParams()
  const [search, setSearch] = useState('')
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (farmerId) return undefined
    const timer = window.setTimeout(() => adminApi.farmers(search).then(setRows).catch((requestError) => setError(getErrorMessage(requestError))), 250)
    return () => window.clearTimeout(timer)
  }, [search, farmerId])
  if (farmerId) return <Detail id={farmerId} />
  return <div className="op-page">
    <header className="op-head"><div><h1>Farmers</h1><p className="muted">Registered accounts. Simulated traffic is not listed.</p></div>
      <label className="search"><Search size={15} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Name or mobile" aria-label="Search farmers" /></label></header>
    <Alert>{error}</Alert>
    <section className="op-panel">{!rows ? <Spinner /> : rows.length === 0 ? <p className="muted pad">No farmers found.</p> : <div className="table-wrap"><table className="q-table"><thead><tr><th>Name</th><th>Mobile</th><th>Village</th><th>Vehicles</th><th>Loads</th></tr></thead><tbody>{rows.map((row) => <tr key={row.id}><td><Link to={`/operator/farmers/${row.id}`}><b>{row.name}</b></Link></td><td>{row.mobile}</td><td>{row.village}, {row.district}</td><td>{row.vehicles}</td><td>{row.submissions}</td></tr>)}</tbody></table></div>}</section>
  </div>
}
