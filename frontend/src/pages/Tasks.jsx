import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { Btn, ErrorBox, Field, Loading, Modal, Page, Panel, Pill, changed, useLoad } from '../ui'
import { PRIORITY, fmtDateTime, fmtDur, fromInputLocal, toInputLocal } from '../util'

function TaskForm({ task, projects, people, onDone, onClose }) {
  const [f, setF] = useState(() => ({ title: task?.title || '', description: task?.description || '', project_id: task?.project_id || '', assignee_id: task?.assignee_id || '', priority: task?.priority || 2,
    due: task?.due_at ? toInputLocal(task.due_at) : '', estimate_minutes: task?.estimate_minutes || 60, category: task?.category || '' }))
  const [err, setErr] = useState(null)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const submit = async (e) => {
    e.preventDefault(); setErr(null)
    const body = { title: f.title, description: f.description, project_id: f.project_id ? +f.project_id : null, assignee_id: f.assignee_id ? +f.assignee_id : undefined, priority: +f.priority,
      due_at: fromInputLocal(f.due), estimate_minutes: +f.estimate_minutes, category: f.category || undefined }
    try { task ? await api.patch(`/tasks/${task.id}`, { ...body, clear_due: !f.due }) : await api.post('/tasks', body); changed(); onDone() } catch (x) { setErr(x) }
  }
  return (
    <Modal title={task ? 'Edit task' : 'New task'} onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <Field label="Title"><input value={f.title} onChange={set('title')} required autoFocus /></Field>
        <Field label="Description"><textarea rows={2} value={f.description} onChange={set('description')} /></Field>
        <div className="grid2" style={{ gridTemplateColumns: '1fr 1fr' }}>
          <Field label="Project"><select value={f.project_id} onChange={set('project_id')}><option value="">No project</option>{projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
          <Field label="Assignee"><select value={f.assignee_id} onChange={set('assignee_id')}><option value="">Me</option>{people.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}</select></Field>
          <Field label="Priority"><select value={f.priority} onChange={set('priority')}>{[1, 2, 3, 4].map((p) => <option key={p} value={p}>{PRIORITY[p]}</option>)}</select></Field>
          <Field label="Deadline"><input type="datetime-local" value={f.due} onChange={set('due')} /></Field>
          <Field label="Estimate (minutes)"><input type="number" min="5" step="5" value={f.estimate_minutes} onChange={set('estimate_minutes')} /></Field>
          <Field label="Category (blank = AI decides)"><input value={f.category} onChange={set('category')} placeholder="auto" /></Field>
        </div>
        <ErrorBox error={err} /><Btn kind="primary">{task ? 'Save changes' : 'Create task'}</Btn>
      </form>
    </Modal>
  )
}

function ProjectsModal({ projects, onClose }) {
  const [f, setF] = useState({ name: '', deadline: '', budget_hours: '' })
  const [err, setErr] = useState(null)
  const add = async (e) => {
    e.preventDefault(); setErr(null)
    try { await api.post('/projects', { name: f.name, deadline: f.deadline || null, start_date: new Date().toISOString().slice(0, 10), budget_hours: f.budget_hours ? +f.budget_hours : null }); setF({ name: '', deadline: '', budget_hours: '' }); changed() } catch (x) { setErr(x) }
  }
  return (
    <Modal title="Projects" onClose={onClose}>
      <table><thead><tr><th>Name</th><th>Tasks</th><th>Deadline</th></tr></thead><tbody>{projects.map((p) => <tr key={p.id}><td>{p.name}</td><td>{p.done_count}/{p.task_count}</td><td>{p.deadline || '-'}</td></tr>)}</tbody></table>
      <form className="stack" onSubmit={add} style={{ marginTop: 16 }}>
        <h3>New project</h3>
        <Field label="Name"><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required /></Field>
        <div className="row"><Field label="Deadline"><input type="date" value={f.deadline} onChange={(e) => setF({ ...f, deadline: e.target.value })} /></Field><Field label="Budget (hours)"><input type="number" min="0" value={f.budget_hours} onChange={(e) => setF({ ...f, budget_hours: e.target.value })} /></Field></div>
        <ErrorBox error={err} /><Btn kind="primary">Create project</Btn>
      </form>
    </Modal>
  )
}

function Card({ t, onEdit }) {
  const upd = async (patch) => { await api.patch(`/tasks/${t.id}`, patch); changed() }
  const del = async () => { if (confirm(`Delete "${t.title}"?`)) { await api.del(`/tasks/${t.id}`); changed() } }
  const start = async () => { await api.post('/time/start', { task_id: t.id }); changed() }
  return (
    <div className={`card p${t.priority} ${t.overdue ? 'overdue' : ''}`}>
      <div className="row spread"><b>{t.title}</b><Pill kind={`p${t.priority}`}>{PRIORITY[t.priority]}</Pill></div>
      <div className="row tight">{t.project_name && <Pill>{t.project_name}</Pill>}<Pill>{t.category}</Pill>{t.overdue && <Pill kind="crit">Overdue</Pill>}</div>
      <div className="small muted">{fmtDateTime(t.due_at)} - est. {fmtDur(t.estimate_minutes)}{t.tracked_minutes ? `, tracked ${fmtDur(t.tracked_minutes)}` : ''}<br />{t.assignee_name}</div>
      {t.status !== 'done' && <label className="small">Progress {t.progress}%<input type="range" min="0" max="100" step="5" defaultValue={t.progress} onMouseUp={(e) => upd({ progress: +e.target.value })} onKeyUp={(e) => upd({ progress: +e.target.value })} aria-label={`Progress of ${t.title}`} /></label>}
      <div className="row tight">
        {t.status !== 'done' && <Btn size="sm" kind="ghost" onClick={start}>Start</Btn>}
        {t.status !== 'done' ? <Btn size="sm" onClick={() => upd({ status: 'done' })}>Done</Btn> : <Btn size="sm" kind="ghost" onClick={() => upd({ status: 'todo', progress: 0 })}>Reopen</Btn>}
        <Btn size="sm" kind="ghost" onClick={() => onEdit(t)}>Edit</Btn><Btn size="sm" kind="ghost" onClick={del}>Delete</Btn>
      </div>
    </div>
  )
}

export default function Tasks() {
  const { user } = useAuth()
  const [scope, setScope] = useState('mine')
  const [project, setProject] = useState('')
  const [q, setQ] = useState('')
  const [modal, setModal] = useState(null)
  const [quick, setQuick] = useState('')
  const [preview, setPreview] = useState(null)
  const [err, setErr] = useState(null)
  const tasks = useLoad(() => api.get(`/tasks?scope=${scope}${project ? `&project_id=${project}` : ''}${q ? `&q=${encodeURIComponent(q)}` : ''}`), [scope, project, q])
  const projects = useLoad(() => api.get('/projects'), [])
  const dir = useLoad(() => api.get('/users/directory'), [])
  const manager = user.role !== 'employee'
  const people = manager ? dir.data || [] : (dir.data || []).filter((u) => u.id === user.id)
  const doPreview = async () => { if (quick.trim()) setPreview(await api.post('/ai/nlp/parse', { text: quick })) }
  const addQuick = async (e) => {
    e.preventDefault(); setErr(null)
    try { const r = await api.post('/ai/assistant', { text: /^(add|create|new|remind|todo|task|i need|i have)/i.test(quick) ? quick : `add task ${quick}` }); setQuick(''); setPreview(null); if (r.intent !== 'add_task') setErr(new Error(r.reply)); changed() } catch (x) { setErr(x) }
  }
  const list = tasks.data || []
  const cols = [['todo', 'To do'], ['in_progress', 'In progress'], ['done', 'Done']]
  return (
    <Page title="Tasks" sub="Create tasks in plain language or with the form. Category, deadline, priority and duration are understood automatically."
      actions={<><Btn kind="ghost" onClick={() => setModal('projects')}>Projects</Btn><Btn kind="primary" onClick={() => setModal({})}>New task</Btn></>}>
      <Panel title="Quick add (natural language)" className="">
        <form className="row" onSubmit={addQuick}>
          <input className="grow" value={quick} onChange={(e) => { setQuick(e.target.value); setPreview(null) }} onBlur={doPreview} placeholder="e.g. Prepare sprint demo slides by Friday 5pm, high priority, 2 hours" aria-label="Quick add task" />
          <Btn type="button" kind="ghost" onClick={doPreview}>Preview</Btn><Btn kind="primary">Add</Btn>
        </form>
        {preview && <p className="small" style={{ marginTop: 10 }}>Understood: <b>{preview.title}</b> - due <b>{preview.due_at ? fmtDateTime(preview.due_at) : 'none'}</b> - priority <b>{PRIORITY[preview.priority]}</b> - <b>{fmtDur(preview.estimate_minutes)}</b> - category <b>{preview.category}</b> {preview.project_name && <>- project <b>{preview.project_name}</b></>}</p>}
        <ErrorBox error={err} />
      </Panel>
      <div className="row" style={{ margin: '16px 0' }}>
        <select style={{ width: 180 }} value={scope} onChange={(e) => setScope(e.target.value)} aria-label="Scope"><option value="mine">My tasks</option><option value="created">Created by me</option>{manager && <option value="team">My team</option>}<option value="all">Everything I can see</option></select>
        <select style={{ width: 200 }} value={project} onChange={(e) => setProject(e.target.value)} aria-label="Project filter"><option value="">All projects</option>{(projects.data || []).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
        <input style={{ width: 220 }} placeholder="Search tasks" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search" />
      </div>
      {tasks.loading && !tasks.data ? <Loading /> : (
        <div className="board">
          {cols.map(([k, label]) => (
            <div className="col" key={k}>
              <h3>{label}<span className="muted">{list.filter((t) => t.status === k).length}</span></h3>
              {list.filter((t) => t.status === k).map((t) => <Card key={t.id} t={t} onEdit={(x) => setModal(x)} />)}
            </div>
          ))}
        </div>
      )}
      {modal === 'projects' && <ProjectsModal projects={projects.data || []} onClose={() => { setModal(null); projects.reload() }} />}
      {modal && modal !== 'projects' && <TaskForm task={modal.id ? modal : null} projects={projects.data || []} people={people} onDone={() => setModal(null)} onClose={() => setModal(null)} />}
    </Page>
  )
}
