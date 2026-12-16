import { useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, planTrip } from './api'
import CheckpointTable from './components/CheckpointTable'
import MapView from './components/MapView'
import RouteCards from './components/RouteCards'
import Timeline from './components/Timeline'
import TripForm from './components/TripForm'
import { dayClock, lb } from './lib/format'
import { positionAt } from './lib/track'
import type { HeatMetric, Plan, TripRequest } from './types'

const STATUS_TEXT = { before: 'not departed', driving: 'driving', stopped: 'on a break', arrived: 'arrived' } as const

export default function App() {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<{ msg: string; retryAt?: number } | null>(null)
  const [selectedId, setSelectedId] = useState(0)
  const [hour, setHour] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [metric, setMetric] = useState<HeatMetric>('risk')
  const [showHeat, setShowHeat] = useState(true)
  const [now, setNow] = useState(() => Date.now())
  const ctrl = useRef<AbortController | null>(null)
  const lastReq = useRef<TripRequest | null>(null)

  const run = async (req: TripRequest) => {
    ctrl.current?.abort()
    const c = new AbortController()
    ctrl.current = c
    lastReq.current = req
    setLoading(true)
    setError(null)
    setPlaying(false)
    try {
      const p = await planTrip(req, c.signal)
      setPlan(p)
      setSelectedId(p.recommendation.route_id)
      setHour(0)
    } catch (e) {
      if ((e as Error).name === 'AbortError') return
      const status = e instanceof ApiError ? e.status : 0
      setError({
        msg: e instanceof ApiError ? e.message : 'Could not reach the server.',
        retryAt: status === 429 ? Date.now() + 60_000 : undefined,
      })
    } finally {
      if (ctrl.current === c) setLoading(false)
    }
  }

  // countdown for the rate-limit message
  useEffect(() => {
    if (!error?.retryAt) return
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [error?.retryAt])

  const selected = plan?.routes.find((r) => r.id === selectedId) ?? plan?.routes[0]
  const heatHour = Math.floor(hour)
  // Slider time is measured from the heatmap's first hour; the truck clock
  // starts at the exact departure minute.
  const truckHours = useMemo(() => {
    if (!plan) return 0
    const offset = (new Date(plan.heatmap.start).getTime() - new Date(plan.input.departure).getTime()) / 3600_000
    return hour + offset
  }, [plan, hour])
  const truckStatus = selected ? STATUS_TEXT[positionAt(selected, truckHours).status] : ''
  const wait = error?.retryAt ? Math.max(0, Math.ceil((error.retryAt - now) / 1000)) : 0

  return (
    <div className="app">
      <aside className="panel">
        <header>
          <h1>
            <span className="logo" aria-hidden="true" /> Weather-aware truck routing
          </h1>
          <p className="muted">Three route options, weather sampled at the truck's ETA, risk scored with load rules.</p>
        </header>
        <TripForm loading={loading} onSubmit={run} />
        {error && (
          <div className="error" role="alert">
            {error.msg}
            {error.retryAt && (
              <button className="link" disabled={wait > 0 || loading} onClick={() => lastReq.current && run(lastReq.current)}>
                {wait > 0 ? `Retry in ${wait}s` : 'Retry now'}
              </button>
            )}
          </div>
        )}
        {plan && selected && (
          <>
            <p className="trip-line muted">
              Departs {dayClock(plan.input.departure)} · {lb(plan.input.load_lb)} · checkpoints every {plan.input.interval_mi} mi
            </p>
            <RouteCards plan={plan} selectedId={selectedId} onSelect={setSelectedId} />
            <CheckpointTable route={selected} />
          </>
        )}
        {!plan && !loading && !error && (
          <div className="empty">
            <p>Enter a trip, or pick one of the examples above.</p>
            <ul className="muted small">
              <li>Routes: OSRM · Weather: Open-Meteo hourly forecast · Places: Photon</li>
              <li>ETAs include a truck speed factor and hours-of-service breaks.</li>
            </ul>
          </div>
        )}
      </aside>
      <main className="stage">
        <MapView
          plan={plan}
          selectedId={selectedId}
          heatHour={heatHour}
          truckHours={truckHours}
          metric={metric}
          showHeat={showHeat}
          onSelectRoute={setSelectedId}
        />
        {loading && <div className="loading" aria-live="polite">Fetching routes and weather along each one…</div>}
        {plan && (
          <Timeline
            start={plan.heatmap.start}
            hours={plan.heatmap.hours}
            value={hour}
            onChange={setHour}
            playing={playing}
            onPlaying={setPlaying}
            metric={metric}
            onMetric={setMetric}
            showHeat={showHeat}
            onShowHeat={setShowHeat}
            truckStatus={truckStatus}
          />
        )}
      </main>
    </div>
  )
}
