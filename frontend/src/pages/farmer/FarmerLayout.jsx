import { useEffect, useState } from 'react'
import { Bell, History as HistoryIcon, Home, LogOut, Plus, Truck } from 'lucide-react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { Brand, LangToggle } from '../../components/parts.jsx'
import { useAuth } from '../../context/AuthContext.jsx'
import { useLang } from '../../i18n.jsx'
import { farmerApi } from '../../services/api.js'

export default function FarmerLayout() {
  const { logout } = useAuth()
  const { t } = useLang()
  const location = useLocation()
  const [unread, setUnread] = useState(0)
  useEffect(() => { farmerApi.dashboard().then((data) => setUnread(data.unread)).catch(() => {}) }, [location.pathname])
  const items = [['/farmer', Home, 'nav.home', true], ['/farmer/history', HistoryIcon, 'nav.history'], ['/farmer/new', Plus, 'nav.new'], ['/farmer/vehicles', Truck, 'nav.vehicles'], ['/farmer/alerts', Bell, 'nav.alerts']]
  return <div className="farmer-shell">
    <header className="topbar farmer-top no-print"><Brand to="/farmer" /><div className="topbar-side"><LangToggle /><button type="button" className="icon-btn" aria-label={t('nav.signout')} onClick={logout}><LogOut size={18} /></button></div></header>
    <main className="farmer-main"><Outlet /></main>
    <nav className="bottom-nav no-print" aria-label="Main">{items.map(([to, Icon, label, end]) => <NavLink key={to} to={to} end={end} className={to === '/farmer/new' ? 'nav-add' : ''}>
      <span className="nav-icon"><Icon size={20} />{to === '/farmer/alerts' && unread > 0 && <i>{unread}</i>}</span>{t(label)}
    </NavLink>)}</nav>
  </div>
}
