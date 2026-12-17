import { BarChart3, FlaskConical, IndianRupee, LayoutDashboard, LogOut, MonitorPlay, ScanLine, Settings2, Truck, Users, Warehouse } from 'lucide-react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import { Brand } from '../../components/parts.jsx'
import { useAuth } from '../../context/AuthContext.jsx'

const ITEMS = [
  ['/operator', LayoutDashboard, 'Control room', true],
  ['/operator/gate', ScanLine, 'Gate check-in'],
  ['/operator/bays', Warehouse, 'Bays'],
  ['/operator/farmers', Users, 'Farmers'],
  ['/operator/rates', IndianRupee, 'Daily rates'],
  ['/operator/analytics', BarChart3, 'Analytics'],
  ['/operator/lab', FlaskConical, 'Scheduler Lab'],
  ['/operator/settings', Settings2, 'Settings'],
]

export default function OperatorLayout() {
  const { user, logout } = useAuth()
  return <div className="op-shell">
    <aside className="op-side">
      <Brand to="/operator" />
      <nav aria-label="Operator">{ITEMS.map(([to, Icon, label, end]) => <NavLink key={to} to={to} end={end}><Icon size={17} /><span>{label}</span></NavLink>)}</nav>
      <div className="op-side-foot">
        <Link to="/board" target="_blank"><MonitorPlay size={16} /><span>Open gate board</span></Link>
        <button type="button" onClick={logout}><LogOut size={16} /><span>Sign out</span></button>
        <small><Truck size={12} /> {user?.name}</small>
      </div>
    </aside>
    <main className="op-main"><Outlet /></main>
  </div>
}
