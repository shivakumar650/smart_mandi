import axios from 'axios'

const TOKEN_KEY = 'smart-mandi-access-token'
const TOKEN_MIGRATED_KEY = 'smart-mandi-session-token-migrated'
const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || '' })

export function getToken() {
  let token = sessionStorage.getItem(TOKEN_KEY)
  if (token || sessionStorage.getItem(TOKEN_MIGRATED_KEY)) return token

  sessionStorage.setItem(TOKEN_MIGRATED_KEY, 'true')
  token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    sessionStorage.setItem(TOKEN_KEY, token)
  }
  return token
}

api.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

const get = async (path, config) => (await api.get(path, config)).data
const post = async (path, body) => (await api.post(path, body)).data
const put = async (path, body) => (await api.put(path, body)).data
const patch = async (path, body) => (await api.patch(path, body)).data

export const getHealth = () => get('/api/health')

export const publicApi = {
  pulse: () => get('/api/public/pulse'),
  board: () => get('/api/public/board'),
  track: (code) => get(`/api/public/track/${encodeURIComponent(code)}`),
  rates: () => get('/api/public/rates'),
  forecast: () => get('/api/public/forecast'),
  crops: () => get('/api/public/crops'),
}

export const authApi = {
  register: (payload) => post('/api/auth/register', payload),
  login: (payload) => post('/api/auth/login', payload),
  demo: () => post('/api/auth/demo'),
  me: () => get('/api/auth/me'),
}

export const farmerApi = {
  dashboard: () => get('/api/farmer/dashboard'),
  vehicles: () => get('/api/farmer/vehicles'),
  createVehicle: (payload) => post('/api/farmer/vehicles', payload),
  submissions: () => get('/api/farmer/submissions'),
  submission: (id) => get(`/api/farmer/submissions/${id}`),
  createSubmission: (payload) => post('/api/farmer/submissions', payload),
  analyze: (payload) => post('/api/farmer/analyze', payload),
  slots: (day) => get('/api/farmer/slots', { params: { day } }),
  image: (id) => get(`/api/farmer/submissions/${id}/image`, { responseType: 'blob' }),
  checkIn: (id) => post(`/api/farmer/tokens/${id}/check-in`),
  cancel: (id) => post(`/api/farmer/tokens/${id}/cancel`),
  notifications: () => get('/api/farmer/notifications'),
  readNotifications: () => post('/api/farmer/notifications/read'),
  notificationPreferences: () => get('/api/farmer/notifications/preferences'),
  saveNotificationPreferences: (payload) => put('/api/farmer/notifications/preferences', payload),
}

export const adminApi = {
  control: () => get('/api/admin/control'),
  action: (id, action, body) => post(`/api/admin/queue/${id}/${action}`, body),
  callNext: (bayId) => post(`/api/admin/bays/${bayId}/call-next`),
  gateLookup: (code) => get(`/api/admin/gate/${encodeURIComponent(code)}`),
  gateCheckIn: (id) => post(`/api/admin/gate/${id}/check-in`),
  farmers: (search = '') => get('/api/admin/farmers', { params: { search } }),
  farmer: (id) => get(`/api/admin/farmers/${id}`),
  submission: (id) => get(`/api/admin/submissions/${id}`),
  image: (id) => get(`/api/admin/submissions/${id}/image`, { responseType: 'blob' }),
  grade: (id, grade) => post(`/api/admin/submissions/${id}/grade`, { grade }),
  confirmCrop: (id, crop) => post(`/api/admin/submissions/${id}/confirm-crop`, { crop }),
  bays: () => get('/api/admin/bays'),
  createBay: (payload) => post('/api/admin/bays', payload),
  updateBay: (id, payload) => put(`/api/admin/bays/${id}`, payload),
  bayStatus: (id, status) => patch(`/api/admin/bays/${id}/status`, { status }),
  rates: () => get('/api/admin/rates'),
  postRates: (entries) => put('/api/admin/rates', entries),
  settings: () => get('/api/admin/settings'),
  saveSettings: (payload) => put('/api/admin/settings', payload),
  analytics: (days) => get('/api/admin/analytics', { params: { days } }),
  simulate: (payload) => post('/api/admin/lab/simulate', payload),
  rush: (count) => post('/api/admin/demo/rush', { count }),
  clearDemo: () => post('/api/admin/demo/clear'),
  download: (path) => get(`/api/admin/reports/${path}`, { responseType: 'blob' }),
}

export function saveToken(token) {
  sessionStorage.setItem(TOKEN_MIGRATED_KEY, 'true')
  sessionStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  const token = sessionStorage.getItem(TOKEN_KEY)
  sessionStorage.removeItem(TOKEN_KEY)
  sessionStorage.setItem(TOKEN_MIGRATED_KEY, 'true')
  if (token && token === localStorage.getItem(TOKEN_KEY)) {
    localStorage.removeItem(TOKEN_KEY)
  }
}

export function getErrorMessage(error) {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((issue) => issue.msg).join(', ')
  if (error?.response?.status === 413) return 'This photo is too large. Please try a smaller one.'
  if (!error?.response && error?.message === 'Network Error') return 'No connection to the mandi server. Check your network and try again.'
  return error?.message || 'Something went wrong. Please try again.'
}
