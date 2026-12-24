import { useState } from 'react'
import { api } from '../api'
import { Btn, ErrorBox, Field, Loading, Page, Panel, Pill, changed, useLoad } from '../ui'

export default function Admin() {
  const users = useLoad(() => api.get('/admin/users'), [])
  const audit = useLoad(() => api.get('/admin/audit?limit=40'), [])
  const stats = useLoad(() => api.get('/admin/stats'), [])
  const [f, setF] = useState({ full_name: '', email: '', password: '', role: 'employee' })
  const [err, setErr] = useState(null)
  const [msg, setMsg] = useState(null)
  const act = async (fn) => { setErr(null); try { await fn(); changed(); users.reload(); audit.reload() } catch (x) { setErr(x) } }
  if (!users.data) return <Loading />
  const managers = users.data.filter((u) => u.role !== 'employee')
  return (
    <Page title="Admin" sub="Users, roles and reporting lines, the audit trail, and the model-improvement loop.">
      <ErrorBox error={err} />{msg && <div className="note" style={{ marginBottom: 12 }}>{msg}</div>}
      <Panel title="Users" right={stats.data && <span className="small muted">{stats.data.users} users, {stats.data.tasks} tasks, {stats.data.time_entries} time entries</span>}>
        <div className="scroll"><table>
          <thead><tr><th>Name</th><th>E-mail</th><th>Role</th><th>Manager</th><th>Active</th></tr></thead>
          <tbody>{users.data.map((u) => (
            <tr key={u.id}><td>{u.full_name}</td><td className="small">{u.email}</td>
              <td><select value={u.role} onChange={(e) => act(() => api.patch(`/admin/users/${u.id}`, { role: e.target.value }))} aria-label={`Role of ${u.full_name}`}><option>employee</option><option>manager</option><option>admin</option></select></td>
              <td><select value={u.manager_id || ''} onChange={(e) => act(() => api.patch(`/admin/users/${u.id}`, { manager_id: e.target.value ? +e.target.value : null }))} aria-label={`Manager of ${u.full_name}`}><option value="">-</option>{managers.filter((m) => m.id !== u.id).map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}</select></td>
              <td><input type="checkbox" checked={u.is_active} onChange={(e) => act(() => api.patch(`/admin/users/${u.id}`, { is_active: e.target.checked }))} aria-label={`Active: ${u.full_name}`} /></td></tr>))}</tbody>
        </table></div>
      </Panel>
      <div className="grid2" style={{ marginTop: 18, gridTemplateColumns: '1fr 1fr' }}>
        <Panel title="Create user">
          <form className="stack" onSubmit={(e) => { e.preventDefault(); act(async () => { await api.post('/admin/users', f); setF({ full_name: '', email: '', password: '', role: 'employee' }) }) }}>
            <Field label="Full name"><input value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} required /></Field>
            <Field label="E-mail"><input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required /></Field>
            <Field label="Temporary password (min 8)"><input type="password" minLength={8} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required /></Field>
            <Field label="Role"><select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option>employee</option><option>manager</option><option>admin</option></select></Field>
            <Btn kind="primary">Create</Btn>
          </form>
        </Panel>
        <Panel title="Model improvement loop">
          <p className="small muted" style={{ marginBottom: 10 }}>Retrains the activity categoriser on every entry people corrected or entered manually, and refreshes the cached productivity models.</p>
          <Btn onClick={() => act(async () => { const r = await api.post('/admin/retrain-models'); setMsg(`Retrained on ${r.seed_samples} seed + ${r.extra_samples} user-labelled samples.`) })}>Retrain models now</Btn>
        </Panel>
      </div>
      <Panel title="Audit log" className="" >
        <div className="scroll"><table><thead><tr><th>When</th><th>User</th><th>Action</th><th>Detail</th><th>IP</th></tr></thead>
          <tbody>{(audit.data || []).map((a) => <tr key={a.id}><td className="nowrap small">{new Date(a.created_at).toLocaleString()}</td><td>{a.user_id ?? '-'}</td><td><Pill>{a.action}</Pill></td><td className="small">{a.detail}</td><td className="small">{a.ip}</td></tr>)}</tbody></table></div>
      </Panel>
    </Page>
  )
}
