import maplibregl, { type ExpressionSpecification, type GeoJSONSource } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { useEffect, useMemo, useRef } from 'react'
import { clock } from '../lib/format'
import { LEVEL_COLORS, levelColor, levelName } from '../lib/risk'
import { positionAt } from '../lib/track'
import type { HeatMetric, Plan } from '../types'

const STYLE = 'https://tiles.openfreemap.org/styles/positron'
const ROUTE_COLORS = ['#1f6feb', '#8250df', '#0e8a7e']

interface Props {
  plan: Plan | null
  selectedId: number
  heatHour: number // integer hour index into the heatmap arrays
  truckHours: number // hours since departure
  metric: HeatMetric
  showHeat: boolean
  onSelectRoute: (id: number) => void
}

/**
 * Heat cells carry one numeric property per hour (h0..h48 for risk, w0.. for
 * wind, etc). Changing the hour only swaps the property a paint expression
 * reads, so the slider never re-uploads data and stays smooth.
 */
function flattenHeat(plan: Plan): GeoJSON.FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: plan.heatmap.cells.features.map((f, i) => {
      const p: Record<string, number> = {}
      f.properties.lv.forEach((v, h) => (p[`h${h}`] = v))
      f.properties.w.forEach((v, h) => (p[`w${h}`] = v))
      f.properties.r.forEach((v, h) => (p[`r${h}`] = v))
      f.properties.s.forEach((v, h) => (p[`s${h}`] = v))
      return { type: 'Feature', id: i, geometry: f.geometry, properties: p }
    }),
  }
}

function heatColor(metric: HeatMetric, hour: number): ExpressionSpecification {
  if (metric === 'risk') {
    return ['match', ['get', `h${hour}`], 0, LEVEL_COLORS[0], 1, LEVEL_COLORS[1], 2, LEVEL_COLORS[2], 3, LEVEL_COLORS[3], 4, LEVEL_COLORS[4], '#999']
  }
  // Continuous ramps; the stops line up with the risk-table bands.
  const stops: Record<Exclude<HeatMetric, 'risk'>, [string, number[]]> = {
    wind: [`w${hour}`, [0, 25, 35, 45, 55]],
    rain: [`r${hour}`, [0, 0.1, 0.25, 0.5, 1.0]],
    snow: [`s${hour}`, [0, 0.5, 1.0, 2.0, 3.0]],
  }
  const [prop, v] = stops[metric]
  return [
    'interpolate', ['linear'], ['get', prop],
    v[0], LEVEL_COLORS[0], v[1], LEVEL_COLORS[1], v[2], LEVEL_COLORS[2], v[3], LEVEL_COLORS[3], v[4], LEVEL_COLORS[4],
  ]
}

function heatOpacity(metric: HeatMetric, hour: number): ExpressionSpecification {
  // Calm cells stay faint so the map underneath is readable; risk stands out.
  const key = metric === 'risk' ? `h${hour}` : `${metric[0]}${hour}`
  const lowCut = { risk: 1, wind: 25, rain: 0.1, snow: 0.5 }[metric]
  return ['case', ['<', ['get', key], lowCut], 0.12, 0.5]
}

export default function MapView({ plan, selectedId, heatHour, truckHours, metric, showHeat, onSelectRoute }: Props) {
  const el = useRef<HTMLDivElement>(null)
  const map = useRef<maplibregl.Map | null>(null)
  const ready = useRef(false)
  const truck = useRef<maplibregl.Marker | null>(null)
  const popup = useRef<maplibregl.Popup | null>(null)
  // Latest props for map event handlers that are registered once.
  const onSelect = useRef(onSelectRoute)
  const planRef = useRef(plan)
  const hourRef = useRef(heatHour)
  useEffect(() => {
    onSelect.current = onSelectRoute
    planRef.current = plan
    hourRef.current = heatHour
  })

  const heatData = useMemo(() => (plan ? flattenHeat(plan) : null), [plan])

  // ---- create the map once
  useEffect(() => {
    if (!el.current) return
    const m = new maplibregl.Map({
      container: el.current,
      style: STYLE,
      center: [-96, 38.5],
      zoom: 3.6,
      attributionControl: { compact: true },
    })
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    m.addControl(new maplibregl.ScaleControl({ unit: 'imperial' }), 'bottom-right')
    popup.current = new maplibregl.Popup({ closeButton: false, closeOnClick: false, maxWidth: '280px', offset: 10 })

    m.on('load', () => {
      const empty: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }
      m.addSource('heat', { type: 'geojson', data: empty })
      m.addSource('routes', { type: 'geojson', data: empty })
      m.addSource('checkpoints', { type: 'geojson', data: empty })
      m.addSource('stops', { type: 'geojson', data: empty })
      m.addSource('ends', { type: 'geojson', data: empty })

      m.addLayer({ id: 'heat', type: 'fill', source: 'heat', paint: { 'fill-color': '#000', 'fill-opacity': 0, 'fill-outline-color': 'rgba(0,0,0,0)' } })
      m.addLayer({
        id: 'route-casing', type: 'line', source: 'routes',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': '#fff', 'line-width': ['case', ['get', 'selected'], 9, 6], 'line-opacity': ['case', ['get', 'selected'], 1, 0.7] },
      })
      m.addLayer({
        id: 'route-line', type: 'line', source: 'routes',
        layout: { 'line-join': 'round', 'line-cap': 'round', 'line-sort-key': ['case', ['get', 'selected'], 1, 0] },
        paint: { 'line-color': ['get', 'color'], 'line-width': ['case', ['get', 'selected'], 5, 3], 'line-opacity': ['case', ['get', 'selected'], 1, 0.55] },
      })
      m.addLayer({
        id: 'checkpoints', type: 'circle', source: 'checkpoints',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 4, 4, 9, 7],
          'circle-color': ['get', 'color'],
          'circle-stroke-color': '#fff',
          'circle-stroke-width': 1.5,
        },
      })
      m.addLayer({
        id: 'stops', type: 'circle', source: 'stops',
        paint: { 'circle-radius': 6, 'circle-color': '#fff', 'circle-stroke-color': '#24292f', 'circle-stroke-width': 2 },
      })
      m.addLayer({
        id: 'stops-label', type: 'symbol', source: 'stops',
        layout: { 'text-field': ['get', 'label'], 'text-size': 11, 'text-offset': [0, 1.3], 'text-font': ['Noto Sans Regular'] },
        paint: { 'text-color': '#24292f', 'text-halo-color': '#fff', 'text-halo-width': 1.5 },
      })
      m.addLayer({
        id: 'ends', type: 'circle', source: 'ends',
        paint: { 'circle-radius': 8, 'circle-color': ['get', 'color'], 'circle-stroke-color': '#fff', 'circle-stroke-width': 3 },
      })

      m.on('click', 'route-line', (e) => {
        const id = e.features?.[0]?.properties?.id
        if (id != null) onSelect.current(Number(id))
      })
      for (const layer of ['route-line', 'checkpoints', 'stops']) {
        m.on('mouseenter', layer, () => (m.getCanvas().style.cursor = 'pointer'))
        m.on('mouseleave', layer, () => (m.getCanvas().style.cursor = ''))
      }
      m.on('mousemove', 'checkpoints', (e) => {
        const p = e.features?.[0]?.properties
        if (!p) return
        popup.current!.setLngLat(e.lngLat).setHTML(p.html).addTo(m)
      })
      m.on('mouseleave', 'checkpoints', () => popup.current!.remove())
      m.on('mousemove', 'stops', (e) => {
        const p = e.features?.[0]?.properties
        if (p) popup.current!.setLngLat(e.lngLat).setHTML(p.html).addTo(m)
      })
      m.on('mouseleave', 'stops', () => popup.current!.remove())
      m.on('mousemove', 'heat', (e) => {
        if (m.queryRenderedFeatures(e.point, { layers: ['checkpoints', 'stops'] }).length) return
        const f = e.features?.[0]
        const pl = planRef.current
        if (!f || !pl) return
        const cell = pl.heatmap.cells.features[Number(f.id)]?.properties
        const h = hourRef.current
        if (!cell) return
        const when = new Date(new Date(pl.heatmap.start).getTime() + h * 3600_000)
        popup.current!
          .setLngLat(e.lngLat)
          .setHTML(
            `<div class="pop"><b style="color:${levelColor(cell.lv[h] as 0)}">${levelName(cell.lv[h] as 0)}</b> · ${clock(when)}` +
              `<div class="pop-grid"><span>Wind</span><b>${cell.w[h]} mph</b><span>Rain</span><b>${cell.r[h]} in/hr</b><span>Snow</span><b>${cell.s[h]} in/hr</b></div></div>`,
          )
          .addTo(m)
      })
      m.on('mouseleave', 'heat', () => popup.current!.remove())

      ready.current = true
      m.fire('dataready')
    })
    map.current = m
    return () => {
      ready.current = false
      m.remove()
      map.current = null
    }
  }, [])

  // ---- push plan data into sources
  useEffect(() => {
    const m = map.current
    if (!m) return
    const apply = () => {
      const src = (id: string) => m.getSource(id) as GeoJSONSource
      if (!plan || !heatData) {
        for (const id of ['heat', 'routes', 'checkpoints', 'stops', 'ends']) src(id).setData({ type: 'FeatureCollection', features: [] })
        truck.current?.remove()
        return
      }
      src('heat').setData(heatData)
      const bounds = new maplibregl.LngLatBounds()
      plan.routes.forEach((r) => r.track.forEach(([x, y]) => bounds.extend([x, y])))
      m.fitBounds(bounds, { padding: { top: 60, bottom: 150, left: 60, right: 60 }, duration: 600 })
      const { origin, destination } = plan.input
      src('ends').setData({
        type: 'FeatureCollection',
        features: [
          { type: 'Feature', geometry: { type: 'Point', coordinates: [origin.lng, origin.lat] }, properties: { color: '#24292f' } },
          { type: 'Feature', geometry: { type: 'Point', coordinates: [destination.lng, destination.lat] }, properties: { color: '#cf222e' } },
        ],
      })
    }
    if (ready.current) apply()
    else m.once('dataready', apply)
  }, [plan, heatData])

  // ---- selection-dependent layers
  useEffect(() => {
    const m = map.current
    if (!m) return
    const apply = () => {
      if (!plan) return
      const src = (id: string) => m.getSource(id) as GeoJSONSource
      src('routes').setData({
        type: 'FeatureCollection',
        features: plan.routes.map((r) => ({
          type: 'Feature',
          geometry: { type: 'LineString', coordinates: r.track.map(([x, y]) => [x, y]) },
          properties: { id: r.id, color: ROUTE_COLORS[r.id % 3], selected: r.id === selectedId },
        })),
      })
      const route = plan.routes.find((r) => r.id === selectedId) ?? plan.routes[0]
      src('checkpoints').setData({
        type: 'FeatureCollection',
        features: route.checkpoints.map((c) => ({
          type: 'Feature',
          geometry: { type: 'Point', coordinates: [c.lng, c.lat] },
          properties: {
            color: levelColor(c.level),
            html:
              `<div class="pop"><b>Mile ${c.mile.toFixed(0)}</b> · ETA ${clock(c.eta)}` +
              `<div class="pop-level" style="background:${levelColor(c.level)}">${levelName(c.level)}</div>` +
              (c.wind_mph == null
                ? '<div class="muted">No forecast this far ahead</div>'
                : `<div class="pop-grid"><span>Wind</span><b>${c.wind_mph} mph</b><span>Gusts</span><b>${c.gust_mph} mph</b><span>Rain</span><b>${c.rain_in_hr} in/hr</b><span>Snow</span><b>${c.snow_in_hr} in/hr</b></div>`) +
              (c.reasons.length ? `<div class="muted">${c.reasons.join('; ')}</div>` : '') +
              '</div>',
          },
        })),
      })
      src('stops').setData({
        type: 'FeatureCollection',
        features: route.stops.map((s) => ({
          type: 'Feature',
          geometry: { type: 'Point', coordinates: [s.lng, s.lat] },
          properties: {
            label: s.kind === 'rest' ? '10h rest' : '30m break',
            html: `<div class="pop"><b>${s.kind === 'rest' ? '10 h off-duty rest' : '30 min break'}</b><div class="muted">Mile ${s.mile.toFixed(0)} · hours-of-service rule</div></div>`,
          },
        })),
      })
    }
    if (ready.current) apply()
    else m.once('dataready', apply)
  }, [plan, selectedId])

  // ---- hour / metric: cheap paint updates only
  useEffect(() => {
    const m = map.current
    if (!m) return
    const apply = () => {
      if (!plan) return
      const h = Math.max(0, Math.min(heatHour, plan.heatmap.hours - 1))
      m.setPaintProperty('heat', 'fill-color', heatColor(metric, h))
      m.setPaintProperty('heat', 'fill-opacity', showHeat ? heatOpacity(metric, h) : 0)
    }
    if (ready.current) apply()
    else m.once('dataready', apply)
  }, [plan, heatHour, metric, showHeat])

  // ---- truck marker
  useEffect(() => {
    const m = map.current
    if (!m || !plan) return
    const route = plan.routes.find((r) => r.id === selectedId) ?? plan.routes[0]
    const pos = positionAt(route, truckHours)
    if (!truck.current) {
      const node = document.createElement('div')
      node.className = 'truck'
      node.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M3 6h11v8h1V9h3.5L21 12v4h-1.2a2.3 2.3 0 0 1-4.4 0H8.6a2.3 2.3 0 0 1-4.4 0H3zm2.4 9.6a1.1 1.1 0 1 0 0 .01zm11.2 0a1.1 1.1 0 1 0 0 .01zM16 10.5V13h4l-1.6-2.5z"/></svg>'
      truck.current = new maplibregl.Marker({ element: node })
    }
    truck.current.setLngLat([pos.lng, pos.lat])
    truck.current.getElement().dataset.status = pos.status
    if (!truck.current.getElement().isConnected) truck.current.addTo(m)
  }, [plan, selectedId, truckHours])

  return <div ref={el} className="map" />
}
