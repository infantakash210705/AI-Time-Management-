import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { Btn, ErrorBox, Field, Loading, Page, Panel, Pill, changed, useLoad } from '../ui'
import { fmtDur, fmtTime, fmtDay, fromInputLocal, toInputLocal } from '../util'

const pad = (n) => String(n).padStart(2, '0')
const clock = (s) => `${pad(Math.floor(s / 60))}:${pad(s % 60)}`

function Pomodoro() {
  const [mode, setMode] = useState('focus')
  const [left, setLeft] = useState(25 * 60)
  const [on, setOn] = useState(false)
  const [done, setDone] = useState(0)
  const ref = useRef()
  useEffect(() => {
    if (!on) return undefined
    ref.current = setInterval(() => setLeft((l) => l - 1), 1000)
    return () => clearInterval(ref.current)
  }, [on])
  useEffect(() => {
    if (left > 0) return
    const next = mode === 'focus' ? ((done + 1) % 4 === 0 ? 'long' : 'break') : 'focus'
    if (mode === 'focus') setDone((d) => d + 1)
    if ('Notification' in window && Notification.permission === 'granted') new Notification(mode === 'focus' ? 'Focus session done - take a break' : 'Break over - back to focus')
    setMode(next); setLeft(next === 'focus' ? 25 * 60 : next === 'long' ? 15 * 60 : 5 * 60)
  }, [left]) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Panel title="Pomodoro focus timer" right={<Pill kind={mode === 'focus' ? 'warn' : 'ok'}>{mode === 'focus' ? 'Focus' : 'Break'}</Pill>}>
      <div className="stack tight"><b style={{ fontSize: '3rem', letterSpacing: '-.04em' }}>{clock(Math.max(0, left))}</b>
        <p className="small muted">{done} focus session(s) completed. 25 min focus, 5 min break, longer break every fourth.</p>
        <div className="row"><Btn onClick={() => setOn(!on)} kind="primary">{on ? 'Pause' : 'Start'}</Btn><Btn kind="ghost" onClick={() => { setOn(false); setMode('focus'); setLeft(25 * 60) }}>Reset</Btn>
          {'Notification' in window && Notification.permission === 'default' && <Btn kind="ghost" onClick={() => Notification.requestPermission()}>Allow alerts</Btn>}</div></div>
    </Panel>
  )
}

export default function TimeTracker() {
  const running = useLoad(() => api.get('/time/running'), [])
  const entries = useLoad(() => api.get('/time/entries?limit=100'), [])
  const tasks = useLoad(() => api.get('/tasks?scope=mine&status=in_progress'), [])
  const todo = useLoad(() => api.get('/tasks?scope=mine&status=todo'), [])
  const cats = useLoad(() => api.get('/time/categories'), [])
  const [sel, setSel] = useState({ task_id: '', description: '' })
  const [rating, setRating] = useState('')
  const [manual, setManual] = useState({ description: '', task_id: '', start: toInputLocal(new Date(Date.now() - 3600000).toISOString()), end: toInputLocal() })
  const [sim, setSim] = useState({ app_name: 'Code', window_title: 'api_routes.py - Visual Studio Code', minutes: 20 })
  const [preview, setPreview] = useState(null)
  const [simResult, setSimResult] = useState(null)
  const [err, setErr] = useState(null)
  const [tick, setTick] = useState(0)
  useEffect(() => { const t = setInterval(() => setTick((x) => x + 1), 1000); return () => clearInterval(t) }, [])
  const act = async (fn) => { setErr(null); try { await fn(); changed() } catch (x) { setErr(x) } }
  const r = running.data
  const secs = r ? Math.floor((Date.now() - new Date(r.start).getTime()) / 1000) : 0
  const allTasks = [...(tasks.data || []), ...(todo.data || [])]
  const classify = async (t) => { setSim({ ...sim, window_title: t }); if (t.length > 2) setPreview(await api.post('/time/auto/classify', { text: `${sim.app_name} ${t}` })) }
  const simulate = () => act(async () => {
    const end = new Date(), start = new Date(end.getTime() - sim.minutes * 60000)
    setSimResult(await api.post('/time/auto/ingest', { activities: [{ app_name: sim.app_name, window_title: sim.window_title, start: start.toISOString(), end: end.toISOString() }] }))
  })
  return (
    <Page title="Time tracker" sub="Track manually, with the timer, or automatically. Every entry is tagged by a machine-learning model that improves when you correct it.">
      <ErrorBox error={err} />
      <div className="grid2" style={{ gridTemplateColumns: '1fr 1fr', marginBottom: 18 }}>
        <Panel title="Timer">
          {r ? (
            <div className="stack tight"><b style={{ fontSize: '2.6rem', letterSpacing: '-.04em' }} data-tick={tick}>{pad(Math.floor(secs / 3600))}:{pad(Math.floor((secs % 3600) / 60))}:{pad(secs % 60)}</b>
              <p>{r.description} <Pill>{r.category}</Pill></p>
              <div className="row"><Field label="How focused were you?"><select value={rating} onChange={(e) => setRating(e.target.value)}><option value="">Skip</option>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} - {['scattered', 'low', 'okay', 'good', 'deep focus'][n - 1]}</option>)}</select></Field>
                <Btn onClick={() => act(() => api.post('/time/stop', { focus_rating: rating ? +rating : null }))}>Stop</Btn></div></div>
          ) : (
            <form className="stack" onSubmit={(e) => { e.preventDefault(); act(() => api.post('/time/start', { task_id: sel.task_id ? +sel.task_id : null, description: sel.description })) }}>
              <Field label="Task"><select value={sel.task_id} onChange={(e) => setSel({ ...sel, task_id: e.target.value })}><option value="">No task</option>{allTasks.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}</select></Field>
              <Field label="What are you working on?"><input value={sel.description} onChange={(e) => setSel({ ...sel, description: e.target.value })} placeholder="optional - category is detected automatically" /></Field>
              <Btn kind="primary">Start timer</Btn>
            </form>
          )}
        </Panel>
        <Pomodoro />
      </div>
      <div className="grid2" style={{ gridTemplateColumns: '1fr 1fr', marginBottom: 18 }}>
        <Panel title="Manual entry">
          <form className="stack" onSubmit={(e) => { e.preventDefault(); act(() => api.post('/time/entries', { description: manual.description, task_id: manual.task_id ? +manual.task_id : null, start: fromInputLocal(manual.start), end: fromInputLocal(manual.end) })) }}>
            <Field label="Description"><input value={manual.description} onChange={(e) => setManual({ ...manual, description: e.target.value })} required /></Field>
            <Field label="Task"><select value={manual.task_id} onChange={(e) => setManual({ ...manual, task_id: e.target.value })}><option value="">No task</option>{allTasks.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}</select></Field>
            <div className="row"><Field label="Start"><input type="datetime-local" value={manual.start} onChange={(e) => setManual({ ...manual, start: e.target.value })} /></Field><Field label="End"><input type="datetime-local" value={manual.end} onChange={(e) => setManual({ ...manual, end: e.target.value })} /></Field></div>
            <Btn>Add entry</Btn>
          </form>
        </Panel>
        <Panel title="Automatic tracking">
          <div className="stack">
            <p className="small muted">Run <code>tracker-agent/agent.py</code> on your computer: it reads the active window and posts it here; the classifier decides what it was and whether it was productive. Try it without the agent:</p>
            <div className="row"><Field label="App"><input value={sim.app_name} onChange={(e) => setSim({ ...sim, app_name: e.target.value })} /></Field><Field label="Minutes"><input type="number" min="1" max="240" value={sim.minutes} onChange={(e) => setSim({ ...sim, minutes: +e.target.value })} /></Field></div>
            <Field label="Window title"><input value={sim.window_title} onChange={(e) => classify(e.target.value)} /></Field>
            {preview && <p className="small">Model says: <b>{preview.category}</b> ({Math.round(preview.confidence * 100)}% sure) - {preview.productive ? 'productive' : 'distraction'}</p>}
            <Btn onClick={simulate}>Send as tracked activity</Btn>
            {simResult && <p className="small note">Created {simResult.entries_created} entr{simResult.entries_created === 1 ? 'y' : 'ies'}: {Object.entries(simResult.minutes_by_category).map(([k, v]) => `${k} ${v} min`).join(', ')}{simResult.linked_to_tasks ? ', linked to a task' : ''}.</p>}
          </div>
        </Panel>
      </div>
      <Panel title="Recent entries" right={<span className="small muted">Fix a category and the model learns from it</span>}>
        {entries.loading && !entries.data ? <Loading /> : (
          <div className="scroll"><table>
            <thead><tr><th>When</th><th>What</th><th>Duration</th><th>Category</th><th>Source</th><th /></tr></thead>
            <tbody>
              {(entries.data || []).map((e) => (
                <tr key={e.id}>
                  <td className="nowrap">{fmtDay(e.start)} {fmtTime(e.start)}</td>
                  <td>{e.description}{e.task_title && <div className="small muted">{e.task_title}</div>}</td>
                  <td className="nowrap">{fmtDur(e.duration_seconds / 60)}</td>
                  <td><select value={e.category} onChange={(ev) => act(() => api.patch(`/time/entries/${e.id}`, { category: ev.target.value }))} aria-label="Category" style={{ width: 150 }}>{(cats.data?.categories || [e.category]).map((c) => <option key={c}>{c}</option>)}</select> {!e.is_productive && <Pill kind="crit">distraction</Pill>}</td>
                  <td><Pill>{e.source}</Pill></td>
                  <td><Btn size="sm" kind="ghost" onClick={() => act(() => api.del(`/time/entries/${e.id}`))}>Delete</Btn></td>
                </tr>
              ))}
            </tbody>
          </table></div>
        )}
      </Panel>
    </Page>
  )
}
