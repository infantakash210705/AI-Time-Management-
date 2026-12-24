import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { Gauge, Heatmap } from '../components/Charts'
import { Btn, ErrorBox, Loading, Page, Panel, Pill, Meter, changed, useLoad } from '../ui'
import { PRIORITY, fmtDateTime, fmtDur, pct, statusLabel } from '../util'

function NlpLab() {
  const [text, setText] = useState('Finish the quarterly report by Friday 5pm, high priority, 2 hours')
  const [r, setR] = useState(null)
  const parse = async (e) => { e.preventDefault(); setR(await api.post('/ai/nlp/parse', { text })) }
  return (
    <Panel title="Language understanding lab" right={<span className="small muted">spaCy + rules + ML</span>}>
      <form className="row" onSubmit={parse}><input className="grow" value={text} onChange={(e) => setText(e.target.value)} aria-label="Sentence to parse" /><Btn>Parse</Btn></form>
      {r && <table style={{ marginTop: 12 }}><tbody>
        <tr><td className="muted">Task</td><td><b>{r.title}</b></td></tr>
        <tr><td className="muted">Due</td><td>{r.due_at ? fmtDateTime(r.due_at) : 'none found'}</td></tr>
        <tr><td className="muted">Priority</td><td>{PRIORITY[r.priority]} {r.priority_detected ? '' : '(default)'}</td></tr>
        <tr><td className="muted">Duration</td><td>{fmtDur(r.estimate_minutes)} {r.duration_detected ? '' : '(default)'}</td></tr>
        <tr><td className="muted">Category (ML)</td><td>{r.category} ({pct(r.category_confidence)})</td></tr>
        {r.people.length > 0 && <tr><td className="muted">People (NER)</td><td>{r.people.join(', ')}</td></tr>}
        <tr><td className="muted">Engine</td><td>{r.engine}</td></tr></tbody></table>}
      <p className="small muted" style={{ marginTop: 10 }}>Voice works the same way: press Voice in the top bar and speak - the browser's free speech recognition turns it into this text.</p>
    </Panel>
  )
}

export default function Insights() {
  const prod = useLoad(() => api.get('/ai/productivity'), [])
  const anom = useLoad(() => api.get('/ai/anomalies'), [])
  const recs = useLoad(() => api.get('/ai/recommendations'), [])
  const alloc = useLoad(() => api.get('/ai/allocation'), [])
  const review = useLoad(() => api.get('/ai/weekly-review'), [])
  const [scan, setScan] = useState(null)
  const [err, setErr] = useState(null)
  const runScan = async () => { try { setScan(await api.post('/ai/anomalies/scan')); changed() } catch (x) { setErr(x) } }
  if (!prod.data || !anom.data) return <Loading />
  const p = prod.data, a = anom.data
  const forecast = p.forecast.filter((d) => d.working_day).map((d) => ({ day: d.weekday, expected: Math.round(d.expected * 100) }))
  const al = alloc.data
  return (
    <Page title="AI insights" sub="What the models have learned about how you work, and what they suggest doing about it.">
      <ErrorBox error={err} />
      {review.data && <div className="hero"><h2>Your weekly review</h2><p style={{ marginTop: 8, maxWidth: '80ch' }}>{review.data.summary}</p></div>}
      <div className="grid2" style={{ marginBottom: 18 }}>
        <Panel title="Predicted productivity" right={<span className="small muted">{p.model.replace('+', ' + ').replaceAll('_', ' ')} - {p.samples} samples{p.r2_holdout !== null ? ` - R2 ${p.r2_holdout}` : ''}</span>}>
          <Heatmap matrix={p.heatmap} />
          <div className="row" style={{ marginTop: 12 }}>
            <span>Best hours: {p.windows.high.length ? p.windows.high.map((w) => <Pill key={w.start} kind="ok">{w.start}-{w.end}</Pill>) : <span className="muted">not enough data</span>}</span>
            <span>Low-energy hours: {p.windows.low.map((w) => <Pill key={w.start} kind="warn">{w.start}-{w.end}</Pill>)}</span>
          </div>
          <p className="small muted" style={{ marginTop: 8 }}>{p.note}</p>
        </Panel>
        <Panel title="Next 7 days (expected focus level)">
          <div style={{ height: 210 }}><ResponsiveContainer><BarChart data={forecast}><CartesianGrid strokeDasharray="3 3" stroke="var(--rule)" vertical={false} /><XAxis dataKey="day" /><YAxis unit="%" domain={[0, 100]} /><Tooltip formatter={(v) => `${v}%`} /><Bar dataKey="expected" fill="var(--tide)" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div>
        </Panel>
      </div>
      <div className="grid2" style={{ marginBottom: 18, gridTemplateColumns: '1fr 1fr' }}>
        <Panel title="Anomaly detection" right={<span className="row tight"><Pill kind={a.status === 'at_risk' ? 'crit' : a.status === 'watch' ? 'warn' : 'ok'}>{statusLabel[a.status]}</Pill><Btn size="sm" kind="ghost" onClick={runScan}>Scan and alert</Btn></span>}>
          <div className="row" style={{ justifyContent: 'space-around' }}><Gauge value={a.burnout_risk} label="Burnout risk" /><Gauge value={a.procrastination_risk} label="Procrastination" /></div>
          {scan && <p className="note small" style={{ marginTop: 8 }}>Scan complete - alerts were sent to you{scan.alerts.some((x) => x.severity !== 'info') ? ' and your manager' : ''}.</p>}
          {a.alerts.length === 0 && <div className="empty">No unusual patterns in the last weeks ({a.data_days} days of data analysed).</div>}
          {a.alerts.map((x) => <div className="rec" key={x.title}><div className="row spread"><b>{x.title}</b><Pill kind={x.severity === 'critical' ? 'crit' : x.severity === 'warning' ? 'warn' : ''}>{x.type}</Pill></div><p className="small muted">{x.message}</p></div>)}
          <p className="small muted" style={{ marginTop: 8 }}>Detectors: explainable rules + IsolationForest on your daily history.</p>
        </Panel>
        <Panel title="Personalised recommendations">
          {recs.data ? recs.data.recommendations.map((r) => (
            <div className="rec" key={r.title}>
              <div className="row spread"><b>{r.title}</b><Pill kind={r.kind === 'strength' ? 'ok' : r.priority === 1 ? 'warn' : ''}>{r.strategy.name}</Pill></div>
              <p className="small muted">{r.why}</p><p className="small">{r.action}</p>
              <p className="small muted"><i>{r.strategy.how}</i></p>
              {r.tools.length > 0 && <p className="small">Free tools: {r.tools.join(' - ')}</p>}
            </div>
          )) : <Loading />}
        </Panel>
      </div>
      {al && (
        <Panel title="Time allocation optimiser" right={<span className="small muted">capacity {fmtDur(al.capacity_minutes)} - demand {fmtDur(al.demand_minutes)}</span>}>
          <Meter value={Math.min(100, al.utilisation * 100)} bad={al.utilisation > 1} />
          {al.messages.map((m) => <p key={m} className="note small" style={{ marginTop: 10 }}>{m}</p>)}
          <p className="small muted" style={{ margin: '10px 0' }}>Estimates are corrected with your history (overall factor {al.estimate_ratios.overall}x from {al.estimate_ratios.samples} finished tasks) and capacity is shared by urgency.</p>
          <div className="scroll"><table>
            <thead><tr><th>Task</th><th>Your estimate</th><th>Adjusted</th><th>Allocated this week</th><th>Due</th></tr></thead>
            <tbody>{[...al.allocation, ...al.deferred].map((t) => <tr key={t.task_id}><td>{t.title} <Pill kind={`p${t.priority}`}>{PRIORITY[t.priority]}</Pill></td><td>{fmtDur(t.estimated_minutes)}</td><td>{fmtDur(t.adjusted_minutes)}</td><td>{t.allocated_minutes ? fmtDur(t.allocated_minutes) : <Pill kind="crit">deferred</Pill>}</td><td className="small">{t.due_at ? fmtDateTime(t.due_at) : '-'}</td></tr>)}</tbody>
          </table></div>
          {al.at_risk.length > 0 && <p className="small" style={{ marginTop: 10 }}><b>Cannot meet deadline:</b> {al.at_risk.map((x) => `${x.title} (${fmtDur(x.shortfall_minutes)} short)`).join('; ')}</p>}
        </Panel>
      )}
      <div style={{ marginTop: 18 }}><NlpLab /></div>
    </Page>
  )
}
