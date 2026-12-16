import type { Place, Plan, TripRequest } from './types'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

function firstMessage(data: unknown): string {
  if (!data || typeof data !== 'object') return 'Something went wrong.'
  const d = data as Record<string, unknown>
  if (typeof d.detail === 'string') return d.detail
  for (const [field, v] of Object.entries(d)) {
    const msg = Array.isArray(v) ? v[0] : typeof v === 'object' ? firstMessage(v) : v
    if (msg) return field === 'non_field_errors' ? String(msg) : `${field.replace('_', ' ')}: ${msg}`
  }
  return 'Something went wrong.'
}

export async function planTrip(req: TripRequest, signal?: AbortSignal): Promise<Plan> {
  const res = await fetch('/api/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
    signal,
  })
  const data = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(firstMessage(data), res.status)
  return data as Plan
}

export async function geocode(q: string, signal?: AbortSignal): Promise<Place[]> {
  const res = await fetch(`/api/geocode?q=${encodeURIComponent(q)}`, { signal })
  if (!res.ok) return []
  const data = await res.json()
  return data.results as Place[]
}
