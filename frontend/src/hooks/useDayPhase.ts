import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { useUiStore, type DayPhase } from '@/stores/ui-store'

export interface DayPhaseInfo {
  phase: DayPhase
  greeting: string
  now: Date
}

export const DayPhaseContext = createContext<DayPhaseInfo | null>(null)

const GREETINGS: Record<DayPhase, string> = {
  night: 'Good night',
  morning: 'Good morning',
  afternoon: 'Good afternoon',
  evening: 'Good evening',
}

/** Phase for a local hour of day (0-23). */
export function getPhaseForHour(hour: number): DayPhase {
  if (hour < 5) return 'night'
  if (hour < 12) return 'morning'
  if (hour < 18) return 'afternoon'
  return 'evening'
}

export function getGreetingForPhase(phase: DayPhase): string {
  return GREETINGS[phase]
}

export function isDayPhase(value: string | null): value is DayPhase {
  return value === 'night' || value === 'morning' || value === 'afternoon' || value === 'evening'
}

/**
 * Resolution priority (spec section 5.2):
 * 1. URL `?phase=` 2. store override 3. automatic from local time.
 */
export function resolvePhase(
  date: Date,
  urlPhase: DayPhase | null,
  storeOverride: DayPhase | null,
): DayPhase {
  return urlPhase ?? storeOverride ?? getPhaseForHour(date.getHours())
}

function readUrlPhase(): DayPhase | null {
  const value = new URLSearchParams(window.location.search).get('phase')
  return isDayPhase(value) ? value : null
}

/** Computes the current phase; re-evaluates every 60s and on visibilitychange. */
export function useComputedDayPhase(): DayPhaseInfo {
  const phaseOverride = useUiStore((state) => state.phaseOverride)
  const [now, setNow] = useState<Date>(() => new Date())

  const refresh = useCallback(() => setNow(new Date()), [])

  useEffect(() => {
    const interval = window.setInterval(refresh, 60_000)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      window.clearInterval(interval)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [refresh])

  const phase = resolvePhase(now, readUrlPhase(), phaseOverride)
  return { phase, greeting: getGreetingForPhase(phase), now }
}

/**
 * Returns the phase info from DayPhaseProvider when present; otherwise
 * computes it directly so the hook also works standalone (e.g. in tests).
 */
export function useDayPhase(): DayPhaseInfo {
  const contextValue = useContext(DayPhaseContext)
  const computed = useComputedDayPhase()
  return contextValue ?? computed
}
