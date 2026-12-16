import type { Level } from '../types'

export const LEVEL_NAMES = ['Low', 'Moderate', 'High', 'Severe', 'No Travel'] as const

// Ordered so that each step reads as "worse" at a glance, and still works for
// red-green colour blindness (lightness rises with severity's darkness).
export const LEVEL_COLORS = ['#3fa66b', '#e2c033', '#ee8a2b', '#d6362f', '#6a1b5d'] as const

export function levelColor(level: Level | null | undefined): string {
  return level == null ? '#9aa3ad' : LEVEL_COLORS[level]
}

export function levelName(level: Level | null | undefined): string {
  return level == null ? 'No forecast' : LEVEL_NAMES[level]
}
