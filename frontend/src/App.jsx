import { useEffect, useRef, useState } from 'react'
import { NavLink, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { api } from './api'
import { useAuth } from './auth'
import { Btn, changed, useLoad } from './ui'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Tasks from './pages/Tasks'
import Planner from './pages/Planner'
import TimeTracker from './pages/TimeTracker'
import Insights from './pages/Insights'
import Reports from './pages/Reports'
import Balance from './pages/Balance'
import Team from './pages/Team'
import Admin from './pages/Admin'
import Delivery from './pages/Delivery'
import Settings from './pages/Settings'

function Clock() {
  const [now, setNow] = useState(new Date())
  useEffect(() => { const t = setInterval(() => setNow(new Date()), 15000); return () => clearInterval(t) }, [])
  return (
    <div className="clock">
      <b>{now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })}</b>
      <span><i />{now.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' })}</span>
    </div>
  )
}

function Bell() {
  const [count, setCount] = useState(0)
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState([])
  const last = useRef(0)
  const poll = async () => {
    try {
      const { count: c } = await api.get('/notifications/unread-count')
      if (c > last.current && last.current !== -1 && 'Notification' in window && Notification.permission === 'granted') {
        const [n] = await api.get('/notifications?unread_only=true&limit=1')
        if (n) new Notification(n.title, { body: n.body })
      }
      last.current = c
      setCount(c)
    } catch { /* offline */ }
  }
  useEffect(() => { poll(); const t = setInterval(poll, 30000); window.addEventListener('timeai:changed', poll); return () => { clearInterval(t); window.removeEventListener('timeai:changed', poll) } }, [])
  const toggle = async () => { if (!open) setItems(await api.get('/notifications?limit=30')); setOpen(!open) }
  const readAll = async () => { await api.post('/notifications/read-all'); setItems(items.map((i) => ({ ...i, read: true }))); setCount(0); last.current = 0 }
  return (
    <div style={{ position: 'relative' }}>
      <button className="bell" onClick={toggle} aria-label={`Notifications, ${count} unread`}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8" /><path d="M10 21a2 2 0 0 0 4 0" /></svg>
        {count > 0 && <em>{count}</em>}
      </button>
      {open && (
        <div className="pop" role="region" aria-label="Notifications">
          <div className="row spread" style={{ padding: '10px 14px' }}>
            <b>Notifications</b>
            <span className="row tight">
              {'Notification' in window && Notification.permission === 'default' && <Btn size="sm" kind="ghost" onClick={() => Notification.requestPermission()}>Desktop alerts</Btn>}
              <Btn size="sm" kind="ghost" onClick={readAll}>Mark all read</Btn>
            </span>
          </div>
          {items.length === 0 && <div className="empty">You are all caught up.</div>}
          {items.map((n) => (
            <div key={n.id} className={`item ${n.read ? '' : 'unread'}`}>
              <b>{n.title}</b>
              <p className="small muted">{n.body}</p>
              <p className="small muted">{new Date(n.created_at).toLocaleString()}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function Omnibar() {
  const [text, setText] = useState('')
  const [reply, setReply] = useState(null)
  const [busy, setBusy] = useState(false)
  const [listening, setListening] = useState(false)
  const recRef = useRef(null)
  const SR = typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : null
  useEffect(() => () => { try { recRef.current?.abort() } catch { /* ignore */ } }, [])
  const send = async (t = text) => {
    if (!t.trim()) return
    setBusy(true)
    try { const r = await api.post('/ai/assistant', { text: t }); setReply(r.reply); setText(''); changed() } catch (e) { setReply(e.message) } finally { setBusy(false) }
  }
  const listen = () => {
    if (listening && recRef.current) { recRef.current.stop(); return }
    if (!SR) return setReply('Voice input needs a browser with the Web Speech API (Chrome, Edge, Safari). You can still type commands.')
    const rec = new SR()
    recRef.current = rec
    rec.lang = navigator.language || 'en-US'
    rec.onresult = (e) => { const t = e.results[0][0].transcript; setText(t); send(t) }
    rec.onend = () => { setListening(false); recRef.current = null }
    rec.onerror = (e) => {
      setListening(false); recRef.current = null
      const messages = {
        'not-allowed': 'Microphone access was denied. Allow microphone permission in your browser settings and try again.',
        'service-not-allowed': 'Speech recognition is blocked by the browser. Try Chrome or Edge over HTTPS/localhost.',
        'audio-capture': 'No microphone was detected. Check that a mic is connected and enabled.',
        'no-speech': 'No speech was detected. Please try again and speak clearly.',
        'network': 'Speech recognition could not reach the browser service. Check your internet connection.',
      }
      setReply(messages[e.error] || `Voice input error: ${e.error || 'unknown error'}. You can still type commands.`)
    }
    try {
      setReply(null)
      setListening(true)
      rec.start()
    } catch (e) {
      setListening(false); recRef.current = null
      setReply(`Could not start microphone: ${e.message}`)
    }
  }
  return (
    <>
      <div className="topbar">
        <form className="omni" onSubmit={(e) => { e.preventDefault(); send() }}>
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Ask or tell me: 'add task finish report by Friday 5pm high priority 2 hours', 'plan my week'..." aria-label="AI assistant command" />
          <Btn type="button" kind={listening ? 'primary' : 'ghost'} onClick={listen} aria-label="Speak a command" title="Voice command (free browser speech recognition)">{listening ? 'Listening...' : 'Voice'}</Btn>
          <Btn kind="primary" disabled={busy}>{busy ? '...' : 'Send'}</Btn>
        </form>
        <Bell />
      </div>
      {reply && <div className="reply" role="status"><span>{reply}</span><button onClick={() => setReply(null)} aria-label="Dismiss">&times;</button></div>}
    </>
  )
}

function Shell() {
  const { user, logout } = useAuth()
  const manager = user.role !== 'employee'
  const link = (to, label) => <NavLink to={to}>{label}</NavLink>
  return (
    <div className="shell">
      <aside className="rail">
        <Clock />
        <nav className="nav" aria-label="Main">
          {link('/', 'Today')}{link('/tasks', 'Tasks')}{link('/planner', 'Planner')}{link('/time', 'Time tracker')}
          <div className="group">INTELLIGENCE</div>
          {link('/insights', 'AI insights')}{link('/reports', 'Reports')}{link('/balance', 'Project balance')}
          {manager && <><div className="group">TEAM</div>{link('/team', 'Team')}</>}
          {user.role === 'admin' && link('/admin', 'Admin')}
          <div className="group">PROJECT</div>
          {link('/delivery', 'Requirements')}{link('/settings', 'Settings')}
        </nav>
        <div className="me"><b>{user.full_name}</b><div className="muted small">{user.role}</div><button onClick={logout}>Sign out</button></div>
      </aside>
      <main className="main">
        <Omnibar />
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/tasks" element={<Tasks />} />
          <Route path="/planner" element={<Planner />} />
          <Route path="/time" element={<TimeTracker />} />
          <Route path="/insights" element={<Insights />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/balance" element={<Balance />} />
          <Route path="/team" element={manager ? <Team /> : <Navigate to="/" />} />
          <Route path="/admin" element={user.role === 'admin' ? <Admin /> : <Navigate to="/" />} />
          <Route path="/delivery" element={<Delivery />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
    </div>
  )
}

export default function App() {
  const { user, ready } = useAuth()
  if (!ready) return <div className="empty">Loading...</div>
  return user ? <Shell /> : <Login />
}
