import { useCallback, useEffect, useRef, useState } from 'react'
import { riskClass } from './util'

export function useLoad(fn, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const fnRef = useRef(fn)
  fnRef.current = fn
  const reload = useCallback(() => {
    setState((s) => ({ ...s, loading: true }))
    return fnRef.current().then((data) => setState({ data, error: null, loading: false }), (error) => setState((s) => ({ data: s.data, error, loading: false })))
  }, [])
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { reload() }, deps)
  useEffect(() => { window.addEventListener('timeai:changed', reload); return () => window.removeEventListener('timeai:changed', reload) }, [reload])
  return { ...state, reload }
}
export const changed = () => window.dispatchEvent(new Event('timeai:changed'))

export const Panel = ({ title, right, children, className = '' }) => (
  <section className={`panel ${className}`}>
    {(title || right) && <header>{title && <h2>{title}</h2>}{right}</header>}
    {children}
  </section>
)
export const Stat = ({ value, label, note }) => <div className="stat panel"><b>{value}</b><span>{label}</span>{note && <small className="muted">{note}</small>}</div>
export const Btn = ({ kind = '', size = '', ...p }) => <button className={`btn ${kind} ${size}`} {...p} />
export const Field = ({ label, children }) => <label className="f">{label}{children}</label>
export const Pill = ({ kind = '', children }) => <span className={`pill ${kind}`}>{children}</span>
export const Meter = ({ value, bad }) => <div className={`meter ${riskClass(value)} ${bad ? 'bad' : ''}`}><i style={{ width: `${Math.min(100, Math.max(0, value))}%` }} /></div>
export const ErrorBox = ({ error }) => (error ? <div className="err" role="alert">{error.message || String(error)}</div> : null)
export const Loading = () => <div className="empty">Loading...</div>

export function Modal({ title, onClose, children }) {
  useEffect(() => { const h = (e) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', h); return () => window.removeEventListener('keydown', h) }, [onClose])
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <div className="row spread" style={{ marginBottom: 14 }}><h2>{title}</h2><Btn kind="ghost" size="sm" onClick={onClose}>Close</Btn></div>
        {children}
      </div>
    </div>
  )
}

export function Page({ title, sub, actions, children }) {
  return (
    <>
      <div className="pagehead"><div><h1>{title}</h1>{sub && <p>{sub}</p>}</div>{actions && <div className="row">{actions}</div>}</div>
      {children}
    </>
  )
}
