import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, getToken, setToken } from './api'

const Ctx = createContext(null)
export const useAuth = () => useContext(Ctx)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [ready, setReady] = useState(false)
  useEffect(() => {
    const out = () => setUser(null)
    window.addEventListener('timeai:logout', out)
    if (getToken()) api.get('/auth/me').then(setUser).catch(() => setToken(null)).finally(() => setReady(true))
    else setReady(true)
    return () => window.removeEventListener('timeai:logout', out)
  }, [])
  const finish = (d) => { setToken(d.access_token); setUser(d.user) }
  const login = useCallback(async (email, password) => finish(await api.post('/auth/login', { email, password })), [])
  const register = useCallback(async (full_name, email, password) => {
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
    finish(await api.post('/auth/register', { full_name, email, password, timezone }))
  }, [])
  const logout = useCallback(() => { setToken(null); setUser(null) }, [])
  const refresh = useCallback(async () => setUser(await api.get('/auth/me')), [])
  return <Ctx.Provider value={{ user, ready, login, register, logout, refresh }}>{children}</Ctx.Provider>
}
