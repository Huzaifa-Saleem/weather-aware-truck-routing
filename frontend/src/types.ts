export type Level = 0 | 1 | 2 | 3 | 4

export interface Place {
  label: string
  lat: number
  lng: number
}

export interface Checkpoint {
  mile: number
  lng: number
  lat: number
  elapsed_s: number
  eta: string
  level: Level | null
  level_name: string
  reasons: string[]
  wind_mph: number | null
  gust_mph: number | null
  rain_in_hr: number | null
  snow_in_hr: number | null
  forecast_hour?: string
}

export interface Stop {
  kind: 'break' | 'rest'
  mile: number
  elapsed_s: number
  duration_s: number
  lng: number
  lat: number
}

export interface Route {
  id: number
  name: string
  summary: string
  distance_mi: number
  driving_s: number
  total_s: number
  arrival: string
  track: [number, number, number][] // lng, lat, hours since departure
  checkpoints: Checkpoint[]
  stops: Stop[]
  miles_by_level: number[]
  avg_risk: number
  max_level: Level
  unknown_checkpoints: number
  rank: number
  recommended: boolean
}

export interface HeatCellProps {
  lv: number[]
  w: number[]
  r: number[]
  s: number[]
}

export interface Plan {
  input: {
    origin: Place
    destination: Place
    departure: string
    load_lb: number
    interval_mi: number
  }
  routes: Route[]
  recommendation: { route_id: number; reason: string }
  heatmap: {
    start: string
    hours: number
    cell_mi: number
    buffer_mi: number
    cells: GeoJSON.FeatureCollection<GeoJSON.Polygon, HeatCellProps>
  }
  assumptions: Record<string, string | number>
}

export interface TripRequest {
  origin: Place
  destination: Place
  departure: string
  load_lb: number
  interval_mi: 10 | 25 | 50
}

export type HeatMetric = 'risk' | 'wind' | 'rain' | 'snow'
