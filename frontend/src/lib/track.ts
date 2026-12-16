import type { Route } from '../types'

/** Where the truck is `hours` after departure, using the route's timed track. */
export function positionAt(route: Route, hours: number): { lng: number; lat: number; status: 'before' | 'driving' | 'stopped' | 'arrived' } {
  const t = route.track
  if (hours <= 0) return { lng: t[0][0], lat: t[0][1], status: hours < 0 ? 'before' : 'driving' }
  const last = t[t.length - 1]
  if (hours >= last[2]) return { lng: last[0], lat: last[1], status: 'arrived' }
  // binary search for the segment containing `hours`
  let lo = 0
  let hi = t.length - 1
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (t[mid][2] <= hours) lo = mid
    else hi = mid
  }
  const [x0, y0, h0] = t[lo]
  const [x1, y1, h1] = t[hi]
  const f = h1 === h0 ? 0 : (hours - h0) / (h1 - h0)
  // During a break or rest the truck sits at the stop, not somewhere between
  // the two track vertices either side of it.
  const stop = route.stops.find((s) => {
    const a = s.elapsed_s / 3600
    return hours >= a && hours < a + s.duration_s / 3600
  })
  if (stop) return { lng: stop.lng, lat: stop.lat, status: 'stopped' }
  return { lng: x0 + (x1 - x0) * f, lat: y0 + (y1 - y0) * f, status: 'driving' }
}
