import { useRef, useState } from 'react'
import { api } from '../api'
import { Btn, ErrorBox, Field, Modal, Page, Panel, changed, useLoad } from '../ui'
import { addDays, fmtDateTime, fmtDur, fmtTime, fromInputLocal, startOfWeek, toInputLocal } from '../util'

const H0 = 7, H1 = 21, PX = 40

function Week({ events, weekStart }) {
  const days = Array.from({ length: 7 }, (_, i) => addDays(weekStart, i))
  const today = new Date().toDateString()
  const nowH = new Date().getHours() + new Date().getMinutes() / 60
  return (
    <div className="week scroll" style={{ minWidth: 720 }}>
      <div className="dayh" style={{ borderLeft: 0 }} />
      {days.map((d) => <div key={d} className={`dayh ${d.toDateString() === today ? 'today' : ''}`}>{d.toLocaleDateString([], { weekday: 'short', day: 'numeric' })}</div>)}
      <div className="gutter" style={{ height: (H1 - H0) * PX }}>{Array.from({ length: H1 - H0 }, (_, i) => <span key={i} style={{ top: i * PX }}>{String(H0 + i).padStart(2, '0')}</span>)}</div>
      {days.map((d) => {
        const evs = events.filter((e) => new Date(e.start).toDateString() === d.toDateString())
        return (
          <div className="daycol" key={d} style={{ height: (H1 - H0) * PX }}>
            {d.toDateString() === today && nowH >= H0 && nowH <= H1 && <div className="nowline" style={{ top: (nowH - H0) * PX }} />}
            {evs.map((e) => {
              const s = new Date(e.start), en = new Date(e.end)
              const top = Math.max(0, (s.getHours() + s.getMinutes() / 60 - H0) * PX)
              const h = Math.max(18, ((en - s) / 3600000) * PX - 2)
              return <div key={e.id} className={`ev ${e.kind}`} style={{ top, height: h }} title={`${e.title}\n${fmtTime(e.start)}-${fmtTime(e.end)}`}>{fmtTime(e.start)} {e.title.replace('Focus: ', '')}</div>
            })}
          </div>
        )
      })}
    </div>
  )
}

export default function Planner() {
  const [offset, setOffset] = useState(0)
  const weekStart = addDays(startOfWeek(), offset * 7)
  const events = useLoad(() => api.get(`/calendar/events?start=${weekStart.toISOString()}&end=${addDays(weekStart, 7).toISOString()}`), [offset])
  const dir = useLoad(() => api.get('/users/directory'), [])
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [err, setErr] = useState(null)
  const [modal, setModal] = useState(false)
  const [m, setM] = useState({ title: 'Meeting', attendees: [], duration: 30 })
  const [slots, setSlots] = useState(null)
  const fileRef = useRef()
  const run = async (path, body) => {
    setBusy(true); setErr(null)
    try { setResult(await api.post(path, body)); changed() } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  const find = async () => {
    setErr(null)
    try { setSlots((await api.post('/schedule/meeting-slots', { attendee_ids: m.attendees, duration_minutes: +m.duration })).slots) } catch (x) { setErr(x) }
  }
  const book = async (s) => {
    try { await api.post('/schedule/meeting', { title: m.title, attendee_ids: m.attendees, start: s.start, end: s.end }); setSlots(null); changed() } catch (x) { setErr(x) }
  }
  const toggle = (id) => setM({ ...m, attendees: m.attendees.includes(id) ? m.attendees.filter((x) => x !== id) : [...m.attendees, id] })
  const importIcs = async (e) => { const f = e.target.files[0]; if (!f) return; try { const r = await api.upload('/calendar/ics/import', f); setResult({ imported: r.imported }); changed() } catch (x) { setErr(x) } e.target.value = '' }
  const people = (dir.data || [])
  return (
    <Page title="Planner" sub="The AI places focus blocks in your best hours, around meetings, lunch and deadlines - never overbooking you."
      actions={<><Btn kind="primary" disabled={busy} onClick={() => run('/schedule/auto', { horizon_days: 7 })}>Auto-plan 7 days</Btn><Btn kind="ghost" disabled={busy} onClick={() => run('/schedule/rebalance', { horizon_days: 7 })}>Rebalance</Btn><Btn kind="ghost" onClick={() => setModal(true)}>Add event</Btn></>}>
      <ErrorBox error={err} />
      {result && (
        <div className="note" style={{ marginBottom: 14 }}>
          {result.imported !== undefined ? `Imported ${result.imported} events.` : <>
            <b>Planned {fmtDur(result.scheduled_minutes)} in {result.scheduled_blocks.length} blocks</b> - {result.conflicts} conflicts, predicted productivity of chosen slots {Math.round(result.avg_predicted_productivity * 100)}% ({result.model}).
            {result.unscheduled.length > 0 && <> Cannot fit before deadline: {result.unscheduled.map((u) => `${u.title} (${fmtDur(u.minutes)})`).join(', ')}.</>}
            {result.workload?.messages?.map((x) => <div key={x}>{x}</div>)}</>}
        </div>
      )}
      <Panel title={`${weekStart.toLocaleDateString([], { day: 'numeric', month: 'long' })} - ${addDays(weekStart, 6).toLocaleDateString([], { day: 'numeric', month: 'long' })}`}
        right={<span className="row tight"><Btn size="sm" kind="ghost" onClick={() => setOffset(offset - 1)}>Previous</Btn><Btn size="sm" kind="ghost" onClick={() => setOffset(0)}>This week</Btn><Btn size="sm" kind="ghost" onClick={() => setOffset(offset + 1)}>Next</Btn></span>}>
        <Week events={events.data || []} weekStart={weekStart} />
        <div className="legend"><span><i style={{ background: 'var(--ink)' }} />Meeting</span><span><i style={{ background: 'var(--sodium)' }} />AI focus block</span><span><i style={{ background: 'var(--blue)' }} />Imported (ICS / Google)</span></div>
      </Panel>
      <div className="grid2" style={{ marginTop: 18, gridTemplateColumns: '1fr 1fr' }}>
        <Panel title="Smart meeting scheduler">
          <div className="stack">
            <Field label="Title"><input value={m.title} onChange={(e) => setM({ ...m, title: e.target.value })} /></Field>
            <Field label="Duration"><select value={m.duration} onChange={(e) => setM({ ...m, duration: e.target.value })}>{[15, 30, 45, 60, 90].map((d) => <option key={d} value={d}>{d} min</option>)}</select></Field>
            <div><div className="small muted" style={{ marginBottom: 6 }}>Attendees</div><div className="row tight">{people.map((p) => <label key={p.id} className="pill" style={{ cursor: 'pointer', background: m.attendees.includes(p.id) ? 'var(--tide-soft)' : undefined }}><input type="checkbox" checked={m.attendees.includes(p.id)} onChange={() => toggle(p.id)} /> {p.full_name}</label>)}</div></div>
            <Btn onClick={find} disabled={m.attendees.length === 0}>Find best slots</Btn>
            {slots && (slots.length === 0 ? <p className="muted">No common free slot in the next 7 days.</p> : <table><tbody>{slots.map((s) => <tr key={s.start}><td>{fmtDateTime(s.start)} - {fmtTime(s.end)}</td><td className="small muted">protects focus: {Math.round((1 - s.focus_cost) * 100)}%</td><td className="right"><Btn size="sm" onClick={() => book(s)}>Book</Btn></td></tr>)}</tbody></table>)}
          </div>
        </Panel>
        <Panel title="Calendar & reminders (free)">
          <div className="stack">
            <p className="small muted">Subscribe your calendar app to your private feed, or move events with .ics files. Google Calendar is optional (Settings).</p>
            <div className="row"><Btn kind="ghost" onClick={() => api.download('/calendar/ics', 'timeai.ics')}>Export .ics</Btn><Btn kind="ghost" onClick={() => fileRef.current.click()}>Import .ics</Btn><input ref={fileRef} type="file" accept=".ics,text/calendar" hidden onChange={importIcs} /></div>
            <p className="small">Reminders run automatically: 24 h and 2 h before deadlines, overdue alerts, and 15 minutes before meetings or focus blocks - in the bell, as desktop notifications, and by e-mail when SMTP is configured.</p>
          </div>
        </Panel>
      </div>
      {modal && <EventModal onClose={() => setModal(false)} />}
    </Page>
  )
}

function EventModal({ onClose }) {
  const [f, setF] = useState({ title: '', start: toInputLocal(), end: toInputLocal(new Date(Date.now() + 3600000).toISOString()), kind: 'meeting' })
  const [err, setErr] = useState(null)
  const submit = async (e) => { e.preventDefault(); try { await api.post('/calendar/events', { ...f, start: fromInputLocal(f.start), end: fromInputLocal(f.end) }); changed(); onClose() } catch (x) { setErr(x) } }
  return (
    <Modal title="Add calendar event" onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <Field label="Title"><input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} required autoFocus /></Field>
        <div className="row"><Field label="Start"><input type="datetime-local" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></Field><Field label="End"><input type="datetime-local" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></Field></div>
        <Field label="Type"><select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}><option value="meeting">Meeting</option><option value="focus">Focus time</option><option value="break">Break</option></select></Field>
        <ErrorBox error={err} /><Btn kind="primary">Add event</Btn>
      </form>
    </Modal>
  )
}
