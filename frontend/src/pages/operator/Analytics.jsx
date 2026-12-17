import { useCallback, useState } from 'react'
import { Download } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Alert, Spinner } from '../../components/parts.jsx'
import useLive from '../../hooks/useLive.js'
import { adminApi, getErrorMessage } from '../../services/api.js'

const INK = '#6b6256'
const GRID = '#e6dfd1'
const SERIES = '#1d8a63'
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const axis = { stroke: INK, fontSize: 12, tickLine: false, axisLine: false }

function Stat({ label, value, note }) {
  return <div className="kpi"><small>{label}</small><b>{value}</b>{note && <span>{note}</span>}</div>
}

function ChartTip({ active, payload, label, unit }) {
  if (!active || !payload?.length) return null
  return <div className="chart-tip"><small>{label}</small><b>{payload[0].value}{unit}</b></div>
}

function Heatmap({ cells }) {
  const hours = [...new Set(cells.map((cell) => cell.hour))].sort((a, b) => a - b)
  if (!hours.length) return <p className="muted pad">No arrivals yet.</p>
  const lookup = Object.fromEntries(cells.map((cell) => [`${cell.weekday}-${cell.hour}`, cell.count]))
  const peak = Math.max(...cells.map((cell) => cell.count), 1)
  return <div className="table-wrap"><table className="heatmap"><thead><tr><th aria-label="Day" />{hours.map((hour) => <th key={hour}>{hour}</th>)}</tr></thead><tbody>{DAYS.map((day, weekday) => <tr key={day}><th>{day}</th>{hours.map((hour) => {
    const count = lookup[`${weekday}-${hour}`] || 0
    return <td key={hour} title={`${day} ${hour}:00, ${count} arrivals`} style={{ background: count ? `rgba(29, 138, 99, ${0.14 + (count / peak) * 0.8})` : undefined, color: count / peak > 0.55 ? '#fff' : undefined }}>{count || ''}</td>
  })}</tr>)}</tbody></table></div>
}

export default function Analytics() {
  const [days, setDays] = useState(14)
  const load = useCallback(() => adminApi.analytics(days), [days])
  const { data, error, reload } = useLive(load)
  const [exportError, setExportError] = useState('')

  async function download(path) {
    setExportError('')
    try {
      const url = URL.createObjectURL(await adminApi.download(path))
      const link = document.createElement('a')
      link.href = url
      link.download = path
      link.click()
      URL.revokeObjectURL(url)
    } catch (requestError) {
      setExportError(getErrorMessage(requestError))
    }
  }

  if (!data) return error ? <Alert>{error}</Alert> : <Spinner label="Loading analytics…" />
  const daily = data.daily.map((row) => ({ ...row, label: row.date.slice(5) }))
  return <div className="op-page">
    <header className="op-head">
      <div><h1>Analytics</h1><p className="muted">Measured from recorded token timestamps.</p></div>
      <div className="demo-tools">
        <div className="segmented">{[7, 14, 30].map((value) => <button key={value} className={days === value ? 'on' : ''} onClick={() => { setDays(value); window.setTimeout(reload, 0) }}>{value} days</button>)}</div>
        <button className="btn ghost small" onClick={() => download('tokens.csv')}><Download size={14} />Tokens CSV</button>
        <button className="btn ghost small" title="Real finished unloads, ready for ml/regression/train.py --csv" onClick={() => download('training-data.csv')}><Download size={14} />Training data</button>
      </div>
    </header>
    <Alert>{error || exportError}</Alert>
    {data.includes_demo_data && <Alert tone="warn">These figures include seeded demo history and simulated traffic. They illustrate the reports and are not measurements from a real mandi.</Alert>}
    <section className="kpi-row">
      <Stat label="Vehicles served" value={data.served} />
      <Stat label="Average wait" value={data.avg_wait != null ? `${Math.round(data.avg_wait)} min` : '—'} />
      <Stat label="Unload estimate error" value={data.duration_mae != null ? `±${data.duration_mae} min` : '—'} note="Mean absolute error" />
      <Stat label="ETA correction" value={`×${data.calibration.speed_factor}`} note={`${data.calibration.samples} recent unloads`} />
    </section>
    <div className="chart-grid">
      <section className="op-panel pad"><h3>Average wait per day (minutes)</h3><div className="chart"><ResponsiveContainer width="100%" height={230}><LineChart data={daily} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}><CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="label" {...axis} minTickGap={24} /><YAxis {...axis} /><Tooltip content={<ChartTip unit=" min" />} /><Line dataKey="avg_wait" stroke={SERIES} strokeWidth={2} dot={false} connectNulls activeDot={{ r: 5, strokeWidth: 2, stroke: '#fff' }} /></LineChart></ResponsiveContainer></div></section>
      <section className="op-panel pad"><h3>Vehicles per day</h3><div className="chart"><ResponsiveContainer width="100%" height={230}><BarChart data={daily} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}><CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="label" {...axis} minTickGap={24} /><YAxis {...axis} allowDecimals={false} /><Tooltip cursor={{ fill: 'rgba(0,0,0,.04)' }} content={<ChartTip unit=" vehicles" />} /><Bar dataKey="vehicles" fill={SERIES} radius={[4, 4, 0, 0]} maxBarSize={22} /></BarChart></ResponsiveContainer></div></section>
      <section className="op-panel pad"><h3>Top crops</h3><div className="chart"><ResponsiveContainer width="100%" height={260}><BarChart layout="vertical" data={data.crops} margin={{ top: 0, right: 12, left: 28, bottom: 0 }}><XAxis type="number" hide /><YAxis type="category" dataKey="crop" {...axis} width={86} /><Tooltip cursor={{ fill: 'rgba(0,0,0,.04)' }} content={<ChartTip unit=" loads" />} /><Bar dataKey="count" fill={SERIES} radius={[0, 4, 4, 0]} maxBarSize={18} /></BarChart></ResponsiveContainer></div></section>
      <section className="op-panel pad"><h3>Bay utilisation</h3><ul className="meter-list">{data.bay_utilization.map((row) => <li key={row.bay}><span>{row.bay}</span><i><em style={{ width: `${row.percent}%` }} /></i><b>{row.percent}%</b></li>)}</ul></section>
      <section className="op-panel pad wide"><h3>Arrivals by weekday and hour</h3><Heatmap cells={data.heatmap} /></section>
    </div>
  </div>
}
