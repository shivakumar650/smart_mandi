import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { authApi, clearToken, getToken, saveToken } from '../services/api.js'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let mounted = true
    if (!getToken()) {
      setLoading(false)
      return () => { mounted = false }
    }
    authApi.me()
      .then((current) => mounted && setUser(current))
      .catch(() => { if (mounted) clearToken() })
      .finally(() => mounted && setLoading(false))
    return () => { mounted = false }
  }, [])

  async function login(identifier, password) {
    return authenticate(identifier, password, 'farmer')
  }

  async function loginAdmin(identifier, password) {
    return authenticate(identifier, password, 'admin')
  }

  async function authenticate(identifier, password, requiredRole) {
    const result = await authApi.login({ identifier, password })
    if (result.user.role !== requiredRole) throw new Error(requiredRole === 'admin' ? 'This account does not have operator access.' : 'Use the operator sign-in for this account.')
    saveToken(result.access_token)
    setUser(result.user)
    return result.user
  }

  async function loginDemo() {
    const result = await authApi.demo()
    saveToken(result.access_token)
    setUser(result.user)
    return result.user
  }

  async function register(payload) {
    await authApi.register(payload)
    return login(payload.mobile, payload.password)
  }

  function logout() {
    clearToken()
    setUser(null)
  }

  const value = useMemo(() => ({ user, loading, login, loginAdmin, loginDemo, register, logout }), [user, loading])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider')
  return value
}
