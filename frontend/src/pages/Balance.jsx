import { useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { Gauge } from '../components/Charts'
import { ErrorBox, Loading, Meter, Page, Panel, Pill, useLoad } from '../ui'
import { fmtDur, healthLabel, pct } from '../util'

const kind = { on_track: 'ok', complete: 'ok', at_risk: 'warn', off_track: 'crit', no_data: '' }

function Detail({ id }) {
  const { data } = useLoad(() => api.get(`/balance/projects/${id}`), [id])
  if (!data) return <Loading />
  return (
    <div className="grid2" style={{ gridTemplateColumns: '1.5fr 1fr', marginTop: 12 }}>
      <div style={{ height: 250 }}><ResponsiveContainer><LineChart data={data.series}><CartesianGrid strokeDasharray="3 3" stroke="var(--rule)" vertical={false} /><XAxis dataKey="week" tickFormatter={(d) => d.slice(5)} /><YAxis unit=" h" /><Tooltip /><Legend />
        <Line dataKey="planned_hours" name="Planned scope" stroke="#6D7C87" strokeDasharray="5 4" dot={false} strokeWidth={2} /><Line dataKey="completed_scope_hours" name="Completed scope" stroke="#2E8B57" strokeWidth={3} dot={false} /><Line dataKey="actual_hours" name="Hours spent" stroke="#D8432F" strokeWidth={2} dot={false} /></LineChart></ResponsiveContainer></div>
      <div><h3 style={{ marginBottom: 8 }}>Who carries the load</h3>
        {data.members.map((m) => <div key={m.user_id} style={{ marginBottom: 10 }}><div className="row spread small"><b>{m.name}</b><span className="muted">{m.open_tasks} open, {fmtDur(m.remaining_minutes)} left</span></div><Meter value={Math.min(100, (m.remaining_minutes / Math.max(...data.members.map((x) => x.remaining_minutes), 1)) * 100)} /></div>)}</div>
    </div>
  )
}

export default function Balance() {
  const { data, error } = useLoad(() => api.get('/balance/overview'), [])
  const [open, setOpen] = useState(null)
  if (!data) return error ? <ErrorBox error={error} /> : <Loading />
  return (
    <Page title="Project balance" sub="Shows how evenly delivery is progressing: schedule performance against the plan, effort efficiency, and how fairly work is spread across people.">
      <div className="grid3" style={{ marginBottom: 18 }}>
        <Panel title="Overall balance score"><Gauge value={data.overall_balance_score ?? 0} label="0 = poor, 100 = perfectly balanced" /></Panel>
        <Panel title="Team workload evenness"><b style={{ fontSize: '2rem' }}>{pct(data.team_evenness)}</b><Meter value={data.team_evenness * 100} /><p className="small muted" style={{ marginTop: 8 }}>100% means everyone carries the same load against their capacity.</p></Panel>
        <Panel title="Rebalancing suggestions">{data.rebalance_suggestions.length ? data.rebalance_suggestions.map((s) => <p key={s} className="small" style={{ marginBottom: 6 }}>{s}</p>) : <p className="muted small">Workload is reasonably even - no moves needed.</p>}</Panel>
      </div>
      <div className="stack">
        {data.projects.map((p) => (
          <Panel key={p.project_id} title={p.name} right={<span className="row tight"><Pill kind={kind[p.health]}>{healthLabel[p.health]}</Pill><Pill>score {p.balance_score}</Pill></span>}>
            <div className="grid4">
              <div><div className="small muted">Complete</div><b style={{ fontSize: '1.6rem' }}>{p.percent_complete}%</b><Meter value={p.percent_complete} /></div>
              <div><div className="small muted">Time elapsed</div><b style={{ fontSize: '1.6rem' }}>{p.elapsed_fraction === null ? '-' : pct(p.elapsed_fraction)}</b><div className="small muted">deadline {p.deadline || 'not set'}</div></div>
              <div><div className="small muted">Schedule index</div><b style={{ fontSize: '1.6rem' }}>{p.schedule_performance_index ?? '-'}</b><div className="small muted">1.0 = exactly on plan</div></div>
              <div><div className="small muted">Hours spent / planned</div><b style={{ fontSize: '1.6rem' }}>{p.actual_hours} / {p.planned_hours}</b><div className="small muted">{p.tasks_done}/{p.tasks_total} tasks done</div></div>
            </div>
            <button className="btn ghost sm" style={{ marginTop: 12 }} onClick={() => setOpen(open === p.project_id ? null : p.project_id)}>{open === p.project_id ? 'Hide burn-up chart' : 'Show burn-up chart and workload'}</button>
            {open === p.project_id && <Detail id={p.project_id} />}
          </Panel>
        ))}
        <Panel title="Capacity vs demand per person (next 7 days)">
          <table><thead><tr><th>Person</th><th>Capacity</th><th>Demand</th><th style={{ width: '40%' }}>Load</th></tr></thead>
            <tbody>{data.team_utilisation.map((u) => <tr key={u.user_id}><td>{u.name}</td><td>{u.capacity_hours} h</td><td>{u.demand_hours} h</td><td><Meter value={Math.min(100, u.utilisation * 100)} bad={u.utilisation > 1} /><span className="small muted">{pct(u.utilisation)}</span></td></tr>)}</tbody></table>
        </Panel>
      </div>
    </Page>
  )
}
