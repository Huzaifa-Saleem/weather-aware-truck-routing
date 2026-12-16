import { useEffect, useRef } from 'react'
import { clock, dayClock } from '../lib/format'
import { LEVEL_COLORS, LEVEL_NAMES } from '../lib/risk'
import type { HeatMetric } from '../types'

interface Props {
  start: string // heatmap hour 0, ISO
  hours: number
  value: number // fractional hours from start
  onChange: (v: number) => void
  playing: boolean
  onPlaying: (p: boolean) => void
  metric: HeatMetric
  onMetric: (m: HeatMetric) => void
  showHeat: boolean
  onShowHeat: (v: boolean) => void
  truckStatus: string
}

const METRICS: { id: HeatMetric; label: string; legend: string[] }[] = [
  { id: 'risk', label: 'Risk', legend: [...LEVEL_NAMES] },
  { id: 'wind', label: 'Wind', legend: ['0', '25', '35', '45', '55+ mph'] },
  { id: 'rain', label: 'Rain', legend: ['0', '0.1', '0.25', '0.5', '1+ in/hr'] },
  { id: 'snow', label: 'Snow', legend: ['0', '0.5', '1', '2', '3+ in/hr'] },
]

export default function Timeline(p: Props) {
  const max = p.hours - 1
  const raf = useRef<number | null>(null)
  const last = useRef<number | null>(null)
  const valueRef = useRef(p.value)
  useEffect(() => {
    valueRef.current = p.value
  })

  // Play: ~2 forecast hours per second, frame-rate independent.
  useEffect(() => {
    if (!p.playing) return
    const tick = (t: number) => {
      const dt = last.current == null ? 0 : (t - last.current) / 1000
      last.current = t
      let v = valueRef.current + dt * 2
      if (v >= max) {
        v = max
        p.onPlaying(false)
      }
      p.onChange(v)
      raf.current = requestAnimationFrame(tick)
    }
    raf.current = requestAnimationFrame(tick)
    return () => {
      if (raf.current) cancelAnimationFrame(raf.current)
      last.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p.playing, max])

  const when = new Date(new Date(p.start).getTime() + p.value * 3600_000)
  const m = METRICS.find((x) => x.id === p.metric)!

  return (
    <div className="timeline">
      <div className="tl-top">
        <button
          className="play"
          aria-label={p.playing ? 'Pause' : 'Play forecast'}
          onClick={() => {
            if (!p.playing && p.value >= max) p.onChange(0)
            p.onPlaying(!p.playing)
          }}
        >
          {p.playing ? '❚❚' : '▶'}
        </button>
        <div className="tl-time">
          <b>{dayClock(when)}</b>
          <span className="muted">+{Math.floor(p.value)}h forecast · truck {p.truckStatus}</span>
        </div>
        <div className="segmented small" role="radiogroup" aria-label="Heatmap layer">
          {METRICS.map((x) => (
            <button key={x.id} role="radio" aria-checked={p.metric === x.id} className={p.metric === x.id ? 'on' : ''} onClick={() => p.onMetric(x.id)}>
              {x.label}
            </button>
          ))}
        </div>
        <label className="toggle">
          <input type="checkbox" checked={p.showHeat} onChange={(e) => p.onShowHeat(e.target.checked)} /> Heatmap
        </label>
      </div>
      <input
        type="range"
        min={0}
        max={max}
        step={0.25}
        value={p.value}
        aria-label="Forecast hour"
        aria-valuetext={`${clock(when)}, plus ${Math.floor(p.value)} hours`}
        onChange={(e) => {
          p.onPlaying(false)
          p.onChange(Number(e.target.value))
        }}
      />
      <div className="tl-scale">
        {[0, 12, 24, 36, 48].filter((h) => h <= max).map((h) => (
          <span key={h} style={{ left: `${(h / max) * 100}%` }}>+{h}h</span>
        ))}
      </div>
      <div className="legend">
        {m.legend.map((l, i) => (
          <span key={l}>
            <i style={{ background: LEVEL_COLORS[i] }} />
            {l}
          </span>
        ))}
      </div>
    </div>
  )
}
