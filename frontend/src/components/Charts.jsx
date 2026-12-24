import { clamp } from '../util'

const H0 = 6, H1 = 22 // visible range of the day ribbon (local hours)

export function DayRibbon({ data, entries = [] }) {
  const start = new Date(data.day_start).getTime()
  const now = new Date(data.now).getTime()
  const pos = (iso) => ((new Date(iso).getTime() - start) / 3600000 - H0) / (H1 - H0) * 100
  const span = (a, b) => { const l = clamp(pos(a), 0, 100), r = clamp(pos(b), 0, 100); return { left: `${l}%`, width: `${Math.max(0.6, r - l)}%` } }
  const hours = Array.from({ length: H1 - H0 }, (_, i) => H0 + i)
  const pred = data.hourly_prediction || []
  const nowPct = pos(new Date(now).toISOString())
  return (
    <div className="ribbon" role="img" aria-label="Today's timeline with meetings, focus blocks and tracked time">
      <div className="hours">{hours.map((h) => <span key={h}>{String(h).padStart(2, '0')}</span>)}</div>
      <div className="lanes">
        <div className="heat" aria-hidden>{hours.map((h) => <i key={h} style={{ opacity: 0.04 + (pred[h] || 0) * 0.34 }} />)}</div>
        {data.events.map((e) => <div key={e.id} className={`bar ${e.kind}`} style={span(e.start, e.end)} title={`${e.title}`}>{e.title.replace('Focus: ', '')}</div>)}
        {entries.map((e) => <div key={e.id} className={`bar tracked ${e.is_productive ? '' : 'off'}`} style={span(e.start, e.end || new Date(now).toISOString())} title={`${e.category}: ${e.description}`}>{e.category}</div>)}
        {nowPct >= 0 && nowPct <= 100 && <div className="now" style={{ left: `${nowPct}%` }} />}
      </div>
      <div className="legend">
        <span><i style={{ background: 'var(--ink)' }} />Meetings</span><span><i style={{ background: 'var(--sodium)' }} />AI focus blocks</span>
        <span><i style={{ background: 'var(--tide)' }} />Tracked, productive</span><span><i style={{ background: 'var(--coral)' }} />Tracked, distraction</span>
        <span><i style={{ background: 'var(--tide)', opacity: 0.35 }} />Predicted focus level (darker = better)</span>
      </div>
    </div>
  )
}

export function Heatmap({ matrix }) {
  const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
  return (
    <div className="scroll">
      <div className="hm" role="img" aria-label="Predicted productivity by weekday and hour" style={{ minWidth: 560 }}>
        <span />{Array.from({ length: 24 }, (_, h) => <span key={h} className="l" style={{ textAlign: 'center' }}>{h % 3 === 0 ? h : ''}</span>)}
        {matrix.map((row, d) => [
          <span key={`l${d}`} className="l">{days[d]}</span>,
          ...row.map((v, h) => <span key={`${d}-${h}`} className="c" title={`${days[d]} ${String(h).padStart(2, '0')}:00 - ${Math.round(v * 100)}%`} style={{ background: `rgba(11,93,91,${0.06 + v * 0.94})` }} />),
        ])}
      </div>
    </div>
  )
}

export function Gauge({ value, label }) {
  const r = 46, c = Math.PI * r
  const color = value >= 60 ? 'var(--coral)' : value >= 30 ? 'var(--sodium)' : 'var(--moss)'
  return (
    <div className="gauge" role="img" aria-label={`${label} ${value} out of 100`}>
      <svg width="120" height="72" viewBox="0 0 120 72">
        <path d="M14 64 A46 46 0 0 1 106 64" fill="none" stroke="var(--fog)" strokeWidth="12" strokeLinecap="round" />
        <path d="M14 64 A46 46 0 0 1 106 64" fill="none" stroke={color} strokeWidth="12" strokeLinecap="round" strokeDasharray={`${(value / 100) * c} ${c}`} />
      </svg>
      <b style={{ marginTop: -34 }}>{value}</b>
      <span className="small muted">{label}</span>
    </div>
  )
}
