import { useEffect, useState } from 'react'
import { api } from '../api'
import { DayRibbon, Gauge } from '../components/Charts'
import { Btn, ErrorBox, Loading, Page, Panel, Pill, Stat, changed, useLoad } from '../ui'
import { PRIORITY, fmtDateTime, fmtDur, fmtHours, pct, statusLabel } from '../util'

function Elapsed({ since }) {
  const [, tick] = useState(0)
  useEffect(() => { const t = setInterval(() => tick((x) => x + 1), 1000); return () => clearInterval(t) }, [])
  const s = Math.max(0, Math.floor((Date.now() - new Date(since).getTime()) / 1000))
  const p = (n) => String(n).padStart(2, '0')
  return <b style={{ fontSize: '2rem', letterSpacing: '-.03em' }}>{p(Math.floor(s / 3600))}:{p(Math.floor((s % 3600) / 60))}:{p(s % 60)}</b>
}

export default function Dashboard() {
  const { data, error, loading, reload } = useLoad(() => api.get('/dashboard/me'), [])
  const entries = useLoad(async () => { const d = await api.get('/dashboard/me'); return api.get(`/time/entries?start=${d.day_start}&end=${d.day_end}`) }, [])
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  if (!data) return error ? <ErrorBox error={error} /> : <Loading />
  const plan = async () => {
    setBusy(true)
    try { const r = await api.post('/schedule/auto', { horizon_days: 2 }); setMsg(`Planned ${fmtDur(r.scheduled_minutes)} in ${r.scheduled_blocks.length} blocks, ${r.conflicts} conflicts.${r.at_risk_tasks ? ` ${r.at_risk_tasks} task(s) cannot fit before the deadline.` : ''}`); changed() } finally { setBusy(false) }
  }
  const start = async (t) => { await api.post('/time/start', { task_id: t.id }); changed() }
  const stop = async () => { await api.post('/time/stop', {}); changed() }
  const w = data.windows
  return (
    <Page title="Today" sub={statusLabel[data.status] === 'Healthy' ? 'Your patterns look healthy. Here is how the day is shaping up.' : 'Some of your patterns need attention - see the alerts on the right.'}
      actions={<Btn kind="primary" onClick={plan} disabled={busy}>{busy ? 'Planning...' : 'Plan my day with AI'}</Btn>}>
      {msg && <div className="note" style={{ marginBottom: 14 }}>{msg}</div>}
      <div className="hero">
        <div className="row spread"><h2>Day ribbon</h2><span className="small muted">Tracked {fmtDur(data.today.tracked_minutes)}, productive {fmtDur(data.today.productive_minutes)}</span></div>
        <DayRibbon data={data} entries={entries.data || []} />
      </div>
      <div className="grid2">
        <div className="stack">
          <Panel title="Up next" right={<a href="/tasks">All tasks</a>}>
            {data.next_tasks.length === 0 && <div className="empty">No open tasks. Add one with the bar above.</div>}
            <table><tbody>
              {data.next_tasks.map((t) => (
                <tr key={t.id}>
                  <td><b>{t.title}</b><div className="small muted">{t.project_name || 'No project'} - {t.category}</div></td>
                  <td className="nowrap"><span className={t.overdue ? 'pill crit' : 'small muted'}>{t.overdue ? 'Overdue ' : ''}{fmtDateTime(t.due_at)}</span></td>
                  <td><Pill kind={`p${t.priority}`}>{PRIORITY[t.priority]}</Pill></td>
                  <td className="right"><Btn size="sm" kind="ghost" onClick={() => start(t)}>Start</Btn></td>
                </tr>
              ))}
            </tbody></table>
          </Panel>
          <Panel title="AI recommendations" right={<a href="/insights">More</a>}>
            {data.recommendations.map((r) => (
              <div className="rec" key={r.title}>
                <div className="row spread"><b>{r.title}</b><Pill kind={r.kind === 'strength' ? 'ok' : r.priority === 1 ? 'warn' : ''}>{r.strategy.name}</Pill></div>
                <p className="small muted">{r.why}</p><p className="small">{r.action}</p>
              </div>
            ))}
          </Panel>
        </div>
        <div className="stack">
          <Panel title="Timer">
            {data.running ? (
              <div className="stack tight"><Elapsed since={data.running.start} /><p>{data.running.description || 'Untitled'} <Pill>{data.running.category}</Pill></p><Btn onClick={stop}>Stop timer</Btn></div>
            ) : <p className="muted">No timer running. Start one from a task or use the Time tracker page.</p>}
          </Panel>
          <Panel title="Wellbeing radar" right={<Pill kind={data.status === 'at_risk' ? 'crit' : data.status === 'watch' ? 'warn' : 'ok'}>{statusLabel[data.status]}</Pill>}>
            <div className="row" style={{ justifyContent: 'space-around' }}><Gauge value={data.burnout_risk} label="Burnout risk" /><Gauge value={data.procrastination_risk} label="Procrastination" /></div>
            {data.alerts.map((a) => <div className="rec" key={a.title}><b>{a.title}</b><p className="small muted">{a.message}</p></div>)}
          </Panel>
          <Panel title="This week">
            <div className="grid3">
              <Stat value={fmtHours(data.week.tracked_hours)} label="Tracked" />
              <Stat value={pct(data.week.productive_ratio)} label="Productive" />
              <Stat value={data.week.tasks_completed} label="Tasks done" />
            </div>
            {w.high[0] && <p className="small" style={{ marginTop: 12 }}>Best focus window: <b>{w.high[0].start}-{w.high[0].end}</b>. Keep it free for hard work.</p>}
          </Panel>
        </div>
      </div>
    </Page>
  )
}
