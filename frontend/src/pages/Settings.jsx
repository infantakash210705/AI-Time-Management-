import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { Btn, ErrorBox, Field, Loading, Page, Panel, Pill, useLoad } from '../ui'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export default function Settings() {
  const { user, refresh, logout } = useAuth()
  const [f, setF] = useState({ ...user })
  const [saved, setSaved] = useState(false)
  const [err, setErr] = useState(null)
  const [cal, setCal] = useState('')
  const [msg, setMsg] = useState(null)
  const integ = useLoad(() => api.get('/integrations/status'), [])
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const days = new Set((f.work_days || '').split(',').filter(Boolean).map(Number))
  const toggleDay = (d) => { const s = new Set(days); s.has(d) ? s.delete(d) : s.add(d); setF({ ...f, work_days: [...s].sort().join(',') }) }
  const save = async (e) => {
    e.preventDefault(); setErr(null); setSaved(false)
    try {
      await api.patch('/users/me', { full_name: f.full_name, job_title: f.job_title, timezone: f.timezone, work_start: f.work_start, work_end: f.work_end, work_days: f.work_days, lunch_start: f.lunch_start,
        lunch_minutes: +f.lunch_minutes, focus_block_minutes: +f.focus_block_minutes, daily_hours_target: +f.daily_hours_target, focus_period: f.focus_period, email_notifications: f.email_notifications })
      await refresh(); setSaved(true)
    } catch (x) { setErr(x) }
  }
  const tell = async (fn) => { setErr(null); setMsg(null); try { setMsg(await fn()) } catch (x) { setErr(x) } }
  const feed = integ.data ? `${window.location.origin}${integ.data.ics_feed_path}` : ''
  const g = integ.data?.google
  const exportData = async () => {
    const blob = new Blob([JSON.stringify(await api.get('/users/me/export'), null, 2)], { type: 'application/json' })
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'my-timeai-data.json'; a.click()
  }
  const del = async () => { if (confirm('Delete your account and all your data permanently?')) { await api.del('/users/me'); logout() } }
  return (
    <Page title="Settings" sub="Your working hours drive the scheduler; integrations and privacy controls live here too.">
      <ErrorBox error={err} />{msg && <div className="note" style={{ marginBottom: 12 }}>{msg}</div>}
      <div className="grid2" style={{ gridTemplateColumns: '1.2fr 1fr' }}>
        <Panel title="Profile and working pattern">
          <form className="stack" onSubmit={save}>
            <div className="row"><Field label="Full name"><input value={f.full_name} onChange={set('full_name')} /></Field><Field label="Job title"><input value={f.job_title || ''} onChange={set('job_title')} /></Field></div>
            <div className="row"><Field label="Work starts"><input type="time" value={f.work_start} onChange={set('work_start')} /></Field><Field label="Work ends"><input type="time" value={f.work_end} onChange={set('work_end')} /></Field>
              <Field label="Lunch at"><input type="time" value={f.lunch_start} onChange={set('lunch_start')} /></Field><Field label="Lunch (min)"><input type="number" min="0" max="180" value={f.lunch_minutes} onChange={set('lunch_minutes')} /></Field></div>
            <div><div className="small muted" style={{ marginBottom: 6 }}>Working days</div><div className="row tight">{DAYS.map((d, i) => <label key={d} className="pill" style={{ cursor: 'pointer', background: days.has(i) ? 'var(--tide-soft)' : undefined }}><input type="checkbox" checked={days.has(i)} onChange={() => toggleDay(i)} /> {d}</label>)}</div></div>
            <div className="row"><Field label="Daily focus-hours target"><input type="number" step="0.5" min="1" max="14" value={f.daily_hours_target} onChange={set('daily_hours_target')} /></Field>
              <Field label="Focus block length (min)"><input type="number" min="25" max="120" step="5" value={f.focus_block_minutes} onChange={set('focus_block_minutes')} /></Field>
              <Field label="Natural peak time"><select value={f.focus_period} onChange={set('focus_period')}><option value="auto">Let the AI learn it</option><option value="morning">Morning person</option><option value="afternoon">Afternoon</option><option value="evening">Evening</option></select></Field></div>
            <div className="row"><Field label="Time zone"><input value={f.timezone} onChange={set('timezone')} list="tzs" /></Field><Btn type="button" kind="ghost" onClick={() => setF({ ...f, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone })}>Use this device's zone</Btn></div>
            <datalist id="tzs">{(Intl.supportedValuesOf ? Intl.supportedValuesOf('timeZone') : []).map((z) => <option key={z} value={z} />)}</datalist>
            <label className="row tight"><input type="checkbox" checked={f.email_notifications} onChange={set('email_notifications')} /> E-mail me reminders and alerts {integ.data && !integ.data.email_configured && <span className="small muted">(server SMTP not configured yet)</span>}</label>
            <div className="row"><Btn type="button" kind="ghost" onClick={() => tell(async () => { const r = await api.post('/notifications/test-email'); return `Test e-mail sent to ${r.sent_to}.` })}>Send test e-mail</Btn><Btn kind="primary">Save settings</Btn>{saved && <Pill kind="ok">Saved</Pill>}</div>
          </form>
        </Panel>
        <div className="stack">
          <Panel title="Calendar integrations">
            {!integ.data ? <Loading /> : (
              <div className="stack">
                <div><b>Free: subscribe via URL (Google, Outlook, Apple, Thunderbird)</b>
                  <p className="small muted" style={{ margin: '4px 0 8px' }}>Paste this private link into "Add calendar from URL". Keep it secret; rotate it any time.</p>
                  <input readOnly value={feed} onFocus={(e) => e.target.select()} aria-label="Private calendar feed URL" />
                  <div className="row" style={{ marginTop: 8 }}><Btn size="sm" kind="ghost" onClick={() => navigator.clipboard?.writeText(feed)}>Copy</Btn><Btn size="sm" kind="ghost" onClick={() => tell(async () => { await api.post('/integrations/ics/rotate'); integ.reload(); return 'New private link created - the old one no longer works.' })}>Rotate link</Btn></div></div>
                <hr style={{ border: 0, borderTop: '1px solid var(--rule)', width: '100%' }} />
                <div><b>Optional: Google Calendar</b> <Pill kind={g.connected ? 'ok' : ''}>{g.connected ? 'connected' : g.oauth_configured ? 'ready to connect' : 'not configured'}</Pill>
                  <p className="small muted" style={{ margin: '4px 0 8px' }}>Two-way sync needs a free OAuth client in Google Cloud (set GOOGLE_CLIENT_ID/SECRET in .env). A plain API key can only read public calendars.</p>
                  <div className="row tight">
                    <Btn size="sm" onClick={() => tell(async () => { window.location.href = (await api.get('/integrations/google/auth-url')).url; return '' })}>Connect Google</Btn>
                    {g.connected && <><Btn size="sm" kind="ghost" onClick={() => tell(async () => { const r = await api.post('/integrations/google/sync'); return `Pushed ${r.pushed} events, imported ${r.imported}.` })}>Sync now</Btn><Btn size="sm" kind="ghost" onClick={() => tell(async () => { await api.del('/integrations/google'); integ.reload(); return 'Disconnected.' })}>Disconnect</Btn></>}
                  </div>
                  <div className="row" style={{ marginTop: 10 }}><input placeholder="public calendar id (uses your API key)" value={cal} onChange={(e) => setCal(e.target.value)} aria-label="Public Google calendar id" />
                    <Btn size="sm" kind="ghost" disabled={!cal} onClick={() => tell(async () => { const r = await api.post('/integrations/google/import-public', { calendar_id: cal }); return `Imported ${r.imported} events.` })}>Import</Btn></div>
                  {g.oauth_configured && <p className="small muted" style={{ marginTop: 6 }}>Redirect URI to register: {g.redirect_uri}</p>}
                </div></div>
            )}
          </Panel>
          <Panel title="Privacy and data">
            <p className="small muted" style={{ marginBottom: 10 }}>You own your data. Export everything we store about you, or erase your account.</p>
            <div className="row"><Btn kind="ghost" onClick={exportData}>Download my data (JSON)</Btn><Btn kind="danger" onClick={del}>Delete my account</Btn></div>
          </Panel>
        </div>
      </div>
    </Page>
  )
}
