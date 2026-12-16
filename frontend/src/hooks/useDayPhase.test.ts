import { describe, expect, it } from 'vitest'
import { getGreetingForPhase, getPhaseForHour, resolvePhase } from './useDayPhase'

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

  it('falls back to local time', () => {
    expect(resolvePhase(nightDate, null, null)).toBe('night')
  })
})
