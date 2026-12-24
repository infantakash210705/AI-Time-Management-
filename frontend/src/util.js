export const PRIORITY = { 1: 'Low', 2: 'Medium', 3: 'High', 4: 'Urgent' }
export const fmtTime = (iso) => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
export const fmtDay = (iso) => new Date(iso).toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' })
export const fmtDateTime = (iso) => (iso ? `${fmtDay(iso)}, ${fmtTime(iso)}` : 'No deadline')
export function fmtDur(minutes) {
  const m = Math.round(minutes || 0)
  if (m < 60) return `${m} min`
  const h = Math.floor(m / 60), r = m % 60
  return r ? `${h} h ${r} min` : `${h} h`
}
export const fmtHours = (h) => `${(h ?? 0).toFixed(1)} h`
export const pct = (x) => `${Math.round((x || 0) * 100)}%`
export function toInputLocal(iso) {
  const d = iso ? new Date(iso) : new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}
export const fromInputLocal = (v) => (v ? new Date(v).toISOString() : null)
export const clamp = (x, a, b) => Math.min(b, Math.max(a, x))
export const startOfWeek = (d = new Date()) => { const x = new Date(d); x.setHours(0, 0, 0, 0); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x }
export const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x }
export const riskClass = (v) => (v >= 60 ? 'bad' : v >= 30 ? 'mid' : '')
export const statusLabel = { healthy: 'Healthy', watch: 'Watch', at_risk: 'Needs attention' }
export const healthLabel = { on_track: 'On track', at_risk: 'At risk', off_track: 'Off track', complete: 'Complete', no_data: 'No dates set' }
