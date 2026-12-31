import { describe, expect, it } from 'vitest'
import {
  FALLBACK_SUN_COORDS,
  getGreetingForPhase,
  getPhaseForHour,
  getPhaseForSun,
  resolvePhase,
} from './useDayPhase'

describe('getPhaseForHour boundaries', () => {
  it.each([
    [0, 'night'],
    [5, 'night'],
    [6, 'day'],
    [11, 'day'],
    [12, 'day'],
    [17, 'day'],
    [18, 'night'],
    [23, 'night'],
  ] as const)('hour %i -> %s', (hour, phase) => {
    expect(getPhaseForHour(hour)).toBe(phase)
  })
})

describe('getGreetingForPhase', () => {
  it('maps every phase to its greeting', () => {
    expect(getGreetingForPhase('day')).toBe('Good day')
    expect(getGreetingForPhase('night')).toBe('Good night')
  })
})

describe('resolvePhase priority', () => {
  const nightDate = new Date(2026, 11, 15, 20, 0, 0)

  it('prefers the URL phase over store override and local time', () => {
    expect(resolvePhase(nightDate, 'day', 'night')).toBe('day')
  })

  it('prefers the store override over local time', () => {
    expect(resolvePhase(nightDate, null, 'day')).toBe('day')
  })

  it('falls back to the automatic sun phase (17:00 Sarajevo in January)', () => {
    expect(resolvePhase(new Date(Date.UTC(2026, 0, 15, 16, 0)), null, null)).toBe('night')
  })
})

describe('getPhaseForSun (Sarajevo local times via UTC instants)', () => {
  // Sarajevo 2026-01-15: sunrise 07:17, sunset 16:34 (CET).
  // Sarajevo 2026-07-15: sunrise 05:17, sunset 20:26 (CEST).
  it.each([
    [Date.UTC(2026, 0, 15, 11, 0), 'day'], // 12:00 local, winter midday
    [Date.UTC(2026, 0, 15, 16, 0), 'night'], // 17:00 local, after winter sunset (fixed hours said day)
    [Date.UTC(2026, 0, 15, 5, 30), 'night'], // 06:30 local, before winter sunrise (fixed hours said day)
    [Date.UTC(2026, 6, 15, 17, 30), 'day'], // 19:30 local, summer evening (fixed hours said night)
    [Date.UTC(2026, 6, 15, 2, 0), 'night'], // 04:00 local, before summer sunrise
  ] as const)('instant %s -> %s', (ms, phase) => {
    expect(getPhaseForSun(new Date(ms), FALLBACK_SUN_COORDS)).toBe(phase)
  })
})
