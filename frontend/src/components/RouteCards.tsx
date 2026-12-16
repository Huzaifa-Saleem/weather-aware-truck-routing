import { clock, hm, mi } from '../lib/format'
import { LEVEL_COLORS, LEVEL_NAMES, levelColor, levelName } from '../lib/risk'
import type { Plan } from '../types'

const ROUTE_COLORS = ['#1f6feb', '#8250df', '#0e8a7e']

export default function RouteCards({ plan, selectedId, onSelect }: { plan: Plan; selectedId: number; onSelect: (id: number) => void }) {
  const ordered = [...plan.routes].sort((a, b) => a.rank - b.rank)
  return (
    <section className="routes" aria-label="Route options">
      <div className="reco">
        <b>Recommended: {plan.routes[plan.recommendation.route_id].name}.</b> {plan.recommendation.reason}
      </div>
      {ordered.map((r) => {
        const total = r.miles_by_level.reduce((a, b) => a + b, 0) || 1
        const rest = r.total_s - r.driving_s
        return (
          <button key={r.id} className={`route-card${r.id === selectedId ? ' selected' : ''}`} onClick={() => onSelect(r.id)} aria-pressed={r.id === selectedId}>
            <div className="rc-head">
              <span className="swatch" style={{ background: ROUTE_COLORS[r.id % 3] }} />
              <span className="rc-name">{r.name}</span>
              <span className="rc-via" title={r.summary}>via {r.summary}</span>
              {r.recommended && <span className="badge">Recommended</span>}
            </div>
            <div className="rc-stats">
              <div><span>Distance</span><b>{mi(r.distance_mi)}</b></div>
              <div><span>Driving</span><b>{hm(r.driving_s)}</b></div>
              <div><span>Arrive</span><b>{clock(r.arrival)}</b></div>
              <div><span>Worst</span><b style={{ color: levelColor(r.max_level) }}>{levelName(r.max_level)}</b></div>
            </div>
            <div className="riskbar" role="img" aria-label={r.miles_by_level.map((m, i) => `${LEVEL_NAMES[i]} ${m.toFixed(0)} miles`).join(', ')}>
              {r.miles_by_level.map((m, i) =>
                m > 0 ? <span key={i} style={{ width: `${(m / total) * 100}%`, background: LEVEL_COLORS[i] }} /> : null,
              )}
            </div>
            <div className="rc-foot">
              {r.miles_by_level.map((m, i) =>
                m > 0 ? (
                  <span key={i}>
                    <i style={{ background: LEVEL_COLORS[i] }} />
                    {LEVEL_NAMES[i]} {m.toFixed(0)} mi
                  </span>
                ) : null,
              )}
              <span className="muted">avg risk {r.avg_risk.toFixed(2)}</span>
              {rest > 0 && <span className="muted">+{hm(rest)} HOS stops</span>}
              {r.unknown_checkpoints > 0 && <span className="muted">{r.unknown_checkpoints} checkpoints past forecast range</span>}
            </div>
          </button>
        )
      })}
    </section>
  )
}
