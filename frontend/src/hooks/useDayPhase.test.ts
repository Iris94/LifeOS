import { describe, expect, it } from 'vitest'
import { getGreetingForPhase, getPhaseForHour, resolvePhase } from './useDayPhase'

describe('getPhaseForHour boundaries', () => {
  it.each([
    [0, 'night'],
    [4, 'night'],
    [5, 'morning'],
    [11, 'morning'],
    [12, 'afternoon'],
    [17, 'afternoon'],
    [18, 'evening'],
    [23, 'evening'],
  ] as const)('hour %i -> %s', (hour, phase) => {
    expect(getPhaseForHour(hour)).toBe(phase)
  })
})

describe('getGreetingForPhase', () => {
  it('maps every phase to its greeting', () => {
    expect(getGreetingForPhase('night')).toBe('Good night')
    expect(getGreetingForPhase('morning')).toBe('Good morning')
    expect(getGreetingForPhase('afternoon')).toBe('Good afternoon')
    expect(getGreetingForPhase('evening')).toBe('Good evening')
  })
})

describe('resolvePhase priority', () => {
  const eveningDate = new Date(2026, 11, 15, 20, 0, 0)

  it('prefers the URL phase over store override and local time', () => {
    expect(resolvePhase(eveningDate, 'night', 'morning')).toBe('night')
  })

  it('prefers the store override over local time', () => {
    expect(resolvePhase(eveningDate, null, 'morning')).toBe('morning')
  })

  it('falls back to local time', () => {
    expect(resolvePhase(eveningDate, null, null)).toBe('evening')
  })
})
