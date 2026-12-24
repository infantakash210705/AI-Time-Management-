const BASE = (typeof window !== 'undefined' && window.__API_BASE__) || '/api'
let token = (typeof localStorage !== 'undefined' && localStorage.getItem('token')) || null
export const setToken = (t) => { token = t; try { t ? localStorage.setItem('token', t) : localStorage.removeItem('token') } catch { /* ignore */ } }
export const getToken = () => token

async function req(path, { method = 'GET', body, form } = {}) {
  const headers = {}
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(BASE + path, { method, headers, body: form || (body !== undefined ? JSON.stringify(body) : undefined) })
  if (res.status === 401 && token && !path.startsWith('/auth/')) { setToken(null); window.dispatchEvent(new Event('timeai:logout')) }
  if (!res.ok) {
    let msg = res.statusText
    try { const j = await res.json(); msg = typeof j.detail === 'string' ? j.detail : (j.detail || []).map((d) => `${(d.loc || []).slice(1).join('.')}: ${d.msg}`).join('; ') || msg } catch { /* ignore */ }
    const e = new Error(msg); e.status = res.status; throw e
  }
  if (res.status === 204) return null
  return res.json()
}
export const api = {
  get: (p) => req(p), post: (p, b = {}) => req(p, { method: 'POST', body: b }), patch: (p, b) => req(p, { method: 'PATCH', body: b }),
  del: (p) => req(p, { method: 'DELETE' }), upload: (p, file) => { const f = new FormData(); f.append('file', file); return req(p, { method: 'POST', form: f }) },
  async download(path, filename) {
    const res = await fetch(BASE + path, { headers: { Authorization: `Bearer ${token}` } })
    if (!res.ok) throw new Error('Download failed')
    const url = URL.createObjectURL(await res.blob())
    const a = document.createElement('a'); a.href = url; a.download = filename; a.click(); URL.revokeObjectURL(url)
  },
}
