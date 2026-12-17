import { lazy, Suspense } from 'react'
import { Navigate, Outlet, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext.jsx'
import { LangProvider } from './i18n.jsx'
import { Spinner } from './components/parts.jsx'

const Landing = lazy(() => import('./pages/public/Landing.jsx'))
const Board = lazy(() => import('./pages/public/Board.jsx'))
const Track = lazy(() => import('./pages/public/Track.jsx'))
const FarmerAuth = lazy(() => import('./pages/farmer/FarmerAuth.jsx'))
const FarmerLayout = lazy(() => import('./pages/farmer/FarmerLayout.jsx'))
const FarmerHome = lazy(() => import('./pages/farmer/FarmerHome.jsx'))
const NewArrival = lazy(() => import('./pages/farmer/NewArrival.jsx'))
const TokenDetail = lazy(() => import('./pages/farmer/TokenDetail.jsx'))
const History = lazy(() => import('./pages/farmer/History.jsx'))
const Vehicles = lazy(() => import('./pages/farmer/Vehicles.jsx'))
const Alerts = lazy(() => import('./pages/farmer/Alerts.jsx'))
const OperatorLogin = lazy(() => import('./pages/operator/OperatorLogin.jsx'))
const OperatorLayout = lazy(() => import('./pages/operator/OperatorLayout.jsx'))
const ControlRoom = lazy(() => import('./pages/operator/ControlRoom.jsx'))
const Gate = lazy(() => import('./pages/operator/Gate.jsx'))
const SubmissionReview = lazy(() => import('./pages/operator/SubmissionReview.jsx'))
const Bays = lazy(() => import('./pages/operator/Bays.jsx'))
const Farmers = lazy(() => import('./pages/operator/Farmers.jsx'))
const Rates = lazy(() => import('./pages/operator/Rates.jsx'))
const Analytics = lazy(() => import('./pages/operator/Analytics.jsx'))
const Lab = lazy(() => import('./pages/operator/Lab.jsx'))
const Settings = lazy(() => import('./pages/operator/Settings.jsx'))

function RoleRoute({ role, login }) {
  const { user, loading } = useAuth()
  if (loading) return <Spinner />
  return user?.role === role ? <Outlet /> : <Navigate to={login} replace />
}

export default function App() {
  return <LangProvider><AuthProvider><Suspense fallback={<Spinner />}><Routes>
    <Route path="/" element={<Landing />} />
    <Route path="/board" element={<Board />} />
    <Route path="/track/:code" element={<Track />} />
    <Route path="/farmer/login" element={<FarmerAuth mode="login" />} />
    <Route path="/farmer/register" element={<FarmerAuth mode="register" />} />
    <Route path="/farmer" element={<RoleRoute role="farmer" login="/farmer/login" />}>
      <Route element={<FarmerLayout />}>
        <Route index element={<FarmerHome />} />
        <Route path="new" element={<NewArrival />} />
        <Route path="tokens/:submissionId" element={<TokenDetail />} />
        <Route path="history" element={<History />} />
        <Route path="vehicles" element={<Vehicles />} />
        <Route path="alerts" element={<Alerts />} />
      </Route>
    </Route>
    <Route path="/operator/login" element={<OperatorLogin />} />
    <Route path="/operator" element={<RoleRoute role="admin" login="/operator/login" />}>
      <Route element={<OperatorLayout />}>
        <Route index element={<ControlRoom />} />
        <Route path="gate" element={<Gate />} />
        <Route path="submissions/:submissionId" element={<SubmissionReview />} />
        <Route path="bays" element={<Bays />} />
        <Route path="farmers" element={<Farmers />} />
        <Route path="farmers/:farmerId" element={<Farmers />} />
        <Route path="rates" element={<Rates />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="lab" element={<Lab />} />
        <Route path="settings" element={<Settings />} />
      </Route>
    </Route>
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes></Suspense></AuthProvider></LangProvider>
}
