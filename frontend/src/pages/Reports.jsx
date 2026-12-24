import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { useAuth } from '../auth'
import { Btn, ErrorBox, Field, Loading, Page, Panel, Stat, useLoad } from '../ui'
import { fmtHours, pct } from '../util'

const COLORS = ['#0B5D5B', '#FFB938', '#3B5BA5', '#D8432F', '#2E8B57', '#8A5CA8', '#C2571A', '#44535E', '#12827D', '#B38600']
const iso = (d) => d.toISOString().slice(0, 10)

export default function Reports() {
  const { user } = useAuth()
  const [from, setFrom] = useState(iso(new Date(Date.now() - 29 * 86400000)))
  const [to, setTo] = useState(iso(new Date()))
  const [scope, setScope] = useState('user')
  const [err, setErr] = useState(null)
  const qs = `start=${from}T00:00:00Z&end=${to}T23:59:59Z&scope=${scope}`
  const rep = useLoad(() => api.get(`/reports/summary?${qs}`), [from, to, scope])
  const dl = (kind) => api.download(`/reports/export.${kind}?${qs}`, `timeai-report.${kind}`).catch(setErr)
  if (!rep.data) return rep.error ? <ErrorBox error={rep.error} /> : <Loading />
  const r = rep.data, u = r.time_usage, t = r.tasks
  return (
    <Page title="Reports" sub="Time usage, productivity trends and task completion for any period."
      actions={<><Btn kind="ghost" onClick={() => dl('csv')}>Export CSV</Btn><Btn kind="primary" onClick={() => dl('pdf')}>Export PDF</Btn></>}>
      <ErrorBox error={err} />
      <div className="row" style={{ marginBottom: 16 }}>
        <Field label="From"><input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
        <Field label="To"><input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
        {user.role !== 'employee' && <Field label="Scope"><select value={scope} onChange={(e) => setScope(e.target.value)}><option value="user">Me</option><option value="team">My team</option></select></Field>}
      </div>
      <div className="grid4" style={{ marginBottom: 18 }}>
        <Stat value={fmtHours(u.total_hours)} label="Tracked" /><Stat value={pct(u.productive_ratio)} label="Productive" note={`${fmtHours(u.productive_hours)} productive`} />
        <Stat value={`${t.completed}/${t.created}`} label="Tasks completed / created" note={t.on_time_rate !== null ? `${pct(t.on_time_rate)} on time` : ''} /><Stat value={t.overdue} label="Overdue now" note={`${t.open} open`} />
      </div>
      <div className="grid2" style={{ marginBottom: 18, gridTemplateColumns: '1.6fr 1fr' }}>
        <Panel title="Hours per day"><div style={{ height: 260 }}><ResponsiveContainer><BarChart data={u.by_day}><CartesianGrid strokeDasharray="3 3" stroke="var(--rule)" vertical={false} /><XAxis dataKey="date" tickFormatter={(d) => d.slice(5)} minTickGap={18} /><YAxis /><Tooltip /><Legend /><Bar dataKey="productive" stackId="a" fill="#0B5D5B" name="Productive" /><Bar dataKey="other" stackId="a" fill="#D8432F" name="Distraction / other" /></BarChart></ResponsiveContainer></div></Panel>
        <Panel title="By category"><div style={{ height: 260 }}><ResponsiveContainer><PieChart><Pie data={u.by_category} dataKey="hours" nameKey="name" innerRadius={50} outerRadius={90}>{u.by_category.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}</Pie><Tooltip formatter={(v) => `${v} h`} /><Legend /></PieChart></ResponsiveContainer></div></Panel>
      </div>
      <div className="grid2" style={{ gridTemplateColumns: '1fr 1fr', marginBottom: 18 }}>
        <Panel title="Productivity trend (7-day average)"><div style={{ height: 240 }}><ResponsiveContainer><LineChart data={r.productivity_trend}><CartesianGrid strokeDasharray="3 3" stroke="var(--rule)" vertical={false} /><XAxis dataKey="date" tickFormatter={(d) => d.slice(5)} minTickGap={18} /><YAxis domain={[0, 1]} tickFormatter={(v) => `${Math.round(v * 100)}%`} /><Tooltip formatter={(v) => pct(v)} /><Line type="monotone" dataKey="ratio_7d" stroke="#0B5D5B" strokeWidth={3} dot={false} name="Productive share" /></LineChart></ResponsiveContainer></div></Panel>
        <Panel title="Tasks created vs completed"><div style={{ height: 240 }}><ResponsiveContainer><BarChart data={t.by_week}><CartesianGrid strokeDasharray="3 3" stroke="var(--rule)" vertical={false} /><XAxis dataKey="week" /><YAxis allowDecimals={false} /><Tooltip /><Legend /><Bar dataKey="created" fill="#3B5BA5" name="Created" /><Bar dataKey="completed" fill="#2E8B57" name="Completed" /></BarChart></ResponsiveContainer></div></Panel>
      </div>
      <div className="grid2" style={{ gridTemplateColumns: '1fr 1fr' }}>
        <Panel title="By project"><table><thead><tr><th>Project</th><th className="right">Hours</th></tr></thead><tbody>{u.by_project.map((p) => <tr key={p.name}><td>{p.name}</td><td className="right">{p.hours}</td></tr>)}</tbody></table></Panel>
        {u.by_user.length > 1 && <Panel title="By person"><table><thead><tr><th>Person</th><th className="right">Hours</th></tr></thead><tbody>{u.by_user.map((p) => <tr key={p.name}><td>{p.name}</td><td className="right">{p.hours}</td></tr>)}</tbody></table></Panel>}
      </div>
    </Page>
  )
}
