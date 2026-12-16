import { useState } from 'react'
import { toLocalInput } from '../lib/format'
import type { Place, TripRequest } from '../types'
import PlaceInput from './PlaceInput'

const EXAMPLES: { name: string; origin: Place; destination: Place; load: number }[] = [
  {
    name: 'Chicago → Memphis',
    origin: { label: 'Chicago, Illinois, US', lat: 41.8781, lng: -87.6298 },
    destination: { label: 'Memphis, Tennessee, US', lat: 35.1495, lng: -90.049 },
    load: 42000,
  },
  {
    name: 'Denver → Salt Lake City',
    origin: { label: 'Denver, Colorado, US', lat: 39.7392, lng: -104.9903 },
    destination: { label: 'Salt Lake City, Utah, US', lat: 40.7608, lng: -111.891 },
    load: 35000,
  },
  {
    name: 'Dallas → Atlanta',
    origin: { label: 'Dallas, Texas, US', lat: 32.7767, lng: -96.797 },
    destination: { label: 'Atlanta, Georgia, US', lat: 33.749, lng: -84.388 },
    load: 28000,
  },
]

function nextHour(): Date {
  const d = new Date()
  d.setMinutes(0, 0, 0)
  d.setHours(d.getHours() + 1)
  return d
}

interface Props {
  loading: boolean
  onSubmit: (req: TripRequest) => void
}

export default function TripForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Place | null>(null)
  const [destination, setDestination] = useState<Place | null>(null)
  const [departure, setDeparture] = useState(toLocalInput(nextHour()))
  const [load, setLoad] = useState('40000')
  const [interval, setIntervalMi] = useState<10 | 25 | 50>(25)
  const [error, setError] = useState<string | null>(null)

  // Bounds for the picker: now .. +7 days (the API's forecast window).
  const [bounds] = useState(() => {
    const now = new Date()
    return { min: toLocalInput(now), max: toLocalInput(new Date(now.getTime() + 7 * 24 * 3600_000)) }
  })

  const submit = (o = origin, d = destination, l = load) => {
    const weight = Number(l)
    if (!o || !d) return setError('Pick an origin and destination from the suggestions.')
    if (!Number.isFinite(weight) || weight < 0 || weight > 200000) return setError('Load must be between 0 and 200,000 lb.')
    const dep = new Date(departure)
    if (Number.isNaN(dep.getTime())) return setError('Choose a departure time.')
    setError(null)
    onSubmit({ origin: o, destination: d, departure: dep.toISOString(), load_lb: weight, interval_mi: interval })
  }

  return (
    <form
      className="trip-form"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} placeholder="City or address" />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} placeholder="City or address" />
      <div className="row">
        <div className="field">
          <label htmlFor="dep">Departure</label>
          <input
            id="dep"
            type="datetime-local"
            value={departure}
            min={bounds.min}
            max={bounds.max}
            onChange={(e) => setDeparture(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="load">Load weight</label>
          <div className="suffix">
            <input id="load" type="number" inputMode="numeric" min={0} max={200000} step={500} value={load} onChange={(e) => setLoad(e.target.value)} />
            <span>lb</span>
          </div>
        </div>
      </div>
      <div className="field">
        <span className="label">Weather checkpoint every</span>
        <div className="segmented" role="radiogroup" aria-label="Checkpoint interval">
          {([10, 25, 50] as const).map((v) => (
            <button type="button" key={v} role="radio" aria-checked={interval === v} className={interval === v ? 'on' : ''} onClick={() => setIntervalMi(v)}>
              {v} mi
            </button>
          ))}
        </div>
      </div>
      {error && <p className="form-error">{error}</p>}
      <button className="primary" type="submit" disabled={loading}>
        {loading ? 'Checking routes and weather…' : 'Find safest route'}
      </button>
      <div className="examples">
        <span>Try:</span>
        {EXAMPLES.map((ex) => (
          <button
            type="button"
            key={ex.name}
            className="link"
            disabled={loading}
            onClick={() => {
              setOrigin(ex.origin)
              setDestination(ex.destination)
              setLoad(String(ex.load))
              submit(ex.origin, ex.destination, String(ex.load))
            }}
          >
            {ex.name}
          </button>
        ))}
      </div>
    </form>
  )
}
