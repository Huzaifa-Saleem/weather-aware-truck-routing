import { clock } from '../lib/format'
import { levelColor, levelName } from '../lib/risk'
import type { Route } from '../types'

export default function CheckpointTable({ route, onHover }: { route: Route; onHover?: (hours: number | null) => void }) {
  return (
    <section className="cp" aria-label={`${route.name} checkpoints`}>
      <h3>
        {route.name} checkpoints <span className="muted">({route.checkpoints.length})</span>
      </h3>
      <div className="cp-scroll">
        <table>
          <thead>
            <tr>
              <th>Mile</th>
              <th>ETA</th>
              <th>Wind</th>
              <th>Rain</th>
              <th>Snow</th>
              <th>Risk</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((c) => (
              <tr key={c.mile} onMouseEnter={() => onHover?.(c.elapsed_s / 3600)} onMouseLeave={() => onHover?.(null)}>
                <td>{c.mile.toFixed(0)}</td>
                <td>{clock(c.eta)}</td>
                <td>{c.wind_mph ?? '–'}</td>
                <td>{c.rain_in_hr ?? '–'}</td>
                <td>{c.snow_in_hr ?? '–'}</td>
                <td>
                  <span className="pill" style={{ background: levelColor(c.level) }} title={c.reasons.join('; ')}>
                    {levelName(c.level)}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted small">Wind in mph (sustained), rain and snow in in/hr, at the forecast hour nearest the truck's ETA.</p>
    </section>
  )
}
