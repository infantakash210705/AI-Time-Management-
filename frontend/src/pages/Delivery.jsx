import { api } from '../api'
import { ErrorBox, Loading, Meter, Page, Panel, Pill, useLoad } from '../ui'

const label = { done: 'Done', ready: 'Ready - needs your setup' }

export default function Delivery() {
  const { data, error } = useLoad(() => api.get('/meta/requirements'), [])
  if (!data) return error ? <ErrorBox error={error} /> : <Loading />
  const all = data.sections.flatMap((s) => s.items)
  const done = all.filter((i) => i.status === 'done').length
  const phase = (n) => { const x = all.filter((i) => i.phase === n); return { total: x.length, done: x.filter((i) => i.status === 'done').length } }
  return (
    <Page title="Requirements coverage" sub="Every requirement from the assignment document, where it lives in this project and how it was verified.">
      <div className="grid4" style={{ marginBottom: 18 }}>
        <Panel title="Overall"><b style={{ fontSize: '2rem' }}>{done}/{all.length}</b><Meter value={(done / all.length) * 100} /><p className="small muted" style={{ marginTop: 6 }}>{all.length - done} item(s) need your own credentials or hosting.</p></Panel>
        {[1, 2, 3].map((n) => { const p = phase(n); return <Panel key={n} title={`Phase ${n}: ${data.phases[n - 1]}`}><b style={{ fontSize: '1.6rem' }}>{p.done}/{p.total}</b><Meter value={p.total ? (p.done / p.total) * 100 : 0} /></Panel> })}
      </div>
      <div className="stack">
        {data.sections.map((s) => (
          <Panel key={s.title} title={s.title} right={<span className="small muted">{s.items.filter((i) => i.status === 'done').length}/{s.items.length}</span>}>
            <div className="scroll"><table><thead><tr><th>Requirement</th><th>Status</th><th>Implemented in</th><th>Verified by</th></tr></thead>
              <tbody>{s.items.map((i) => <tr key={i.req}><td>{i.req}</td><td><Pill kind={i.status === 'done' ? 'ok' : 'warn'}>{label[i.status]}</Pill></td><td className="small">{i.where}</td><td className="small muted">{i.verified}</td></tr>)}</tbody></table></div>
          </Panel>
        ))}
      </div>
    </Page>
  )
}
