import { useState } from 'react'
import { api } from '../api'
import { Heatmap } from '../components/Charts'
import { ErrorBox, Loading, Meter, Page, Panel, Pill, useLoad } from '../ui'
import { fmtHours, pct, statusLabel } from '../util'

function Member({ m }) {
  const [open, setOpen] = useState(false)
  const detail = useLoad(() => (open ? Promise.all([api.get(`/ai/productivity?user_id=${m.user_id}`), api.get(`/ai/recommendations?user_id=${m.user_id}`)]) : Promise.resolve(null)), [open])
  return (
    <Panel title={m.name} right={<Pill kind={m.status === 'at_risk' ? 'crit' : m.status === 'watch' ? 'warn' : 'ok'}>{statusLabel[m.status]}</Pill>}>
      <p className="small muted">{m.job_title}</p>
      <div className="stack tight" style={{ margin: '10px 0' }}>
        <div className="small row spread"><span>Burnout risk</span><b>{m.burnout_risk}</b></div><Meter value={m.burnout_risk} />
        <div className="small row spread"><span>Procrastination</span><b>{m.procrastination_risk}</b></div><Meter value={m.procrastination_risk} />
        <div className="small row spread"><span>Workload vs capacity</span><b>{pct(m.workload_utilisation)}</b></div><Meter value={Math.min(100, m.workload_utilisation * 100)} bad={m.workload_utilisation > 1} />
      </div>
      <p className="small">{fmtHours(m.kpis.tracked_hours)} tracked, {pct(m.kpis.productive_ratio)} productive, {m.kpis.tasks_completed} tasks done this week. {m.open_tasks} open{m.at_risk_tasks ? `, ${m.at_risk_tasks} at risk of missing deadline` : ''}.</p>
      {m.alerts.map((a) => <div className="rec" key={a.title}><b>{a.title}</b><p className="small muted">{a.message}</p></div>)}
      <button className="btn ghost sm" onClick={() => setOpen(!open)}>{open ? 'Hide details' : 'Productivity pattern and advice'}</button>
      {open && (detail.data ? (
        <div style={{ marginTop: 12 }}>
          <Heatmap matrix={detail.data[0].heatmap} />
          <p className="small" style={{ marginTop: 8 }}>Best hours: {detail.data[0].windows.high.map((w) => `${w.start}-${w.end}`).join(', ') || 'n/a'}</p>
          {detail.data[1].recommendations.slice(0, 3).map((r) => <div className="rec" key={r.title}><b>{r.title}</b><p className="small muted">{r.action}</p></div>)}
        </div>) : <Loading />)}
    </Panel>
  )
}

export default function Team() {
  const { data, error } = useLoad(() => api.get('/dashboard/team'), [])
  if (!data) return error ? <ErrorBox error={error} /> : <Loading />
  return (
    <Page title="Team" sub="Early-warning view for managers: who is burning out, who is slipping, and who has spare capacity. Alerts also arrive in your notifications.">
      {data.attention.length > 0 && <div className="note" style={{ marginBottom: 16 }}>Needs attention: <b>{data.attention.join(', ')}</b></div>}
      <div className="gridauto" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(340px, 1fr))' }}>{data.members.map((m) => <Member key={m.user_id} m={m} />)}</div>
      {data.members.length === 0 && <div className="empty">No team members yet. An admin can assign people to you in the Admin page.</div>}
    </Page>
  )
}
