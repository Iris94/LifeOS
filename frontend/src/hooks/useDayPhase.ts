import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { useUiStore, type DayPhase } from '@/stores/ui-store'

export interface DayPhaseInfo {
  phase: DayPhase
  greeting: string
  now: Date
}

export const DayPhaseContext = createContext<DayPhaseInfo | null>(null)

const GREETINGS: Record<DayPhase, string> = {
  day: 'Good day',
  night: 'Good night',
}

/** Phase for a local hour of day (0-23): day is 06:00-17:59, night otherwise. */
export function getPhaseForHour(hour: number): DayPhase {
  return hour >= 6 && hour < 18 ? 'day' : 'night'
}

export function getGreetingForPhase(phase: DayPhase): string {
  return GREETINGS[phase]
}

export function isDayPhase(value: string | null): value is DayPhase {
  return value === 'day' || value === 'night'
}

/**
 * Resolution priority:
 * 1. URL `?phase=day|night` 2. store override 3. automatic from local time.
 */
export function resolvePhase(
  date: Date,
  urlPhase: DayPhase | null,
  storeOverride: DayPhase | null,
): DayPhase {
  return urlPhase ?? storeOverride ?? getPhaseForHour(date.getHours())
}

/**
 * Reads a persisted store override defensively: older persisted values
 * (from the previous four-phase scheme) are not valid DayPhases anymore
 * and must fall back to automatic instead of selecting a missing palette.
 */
function validOverride(value: DayPhase | null): DayPhase | null {
  return isDayPhase(value) ? value : null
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

  const phase = resolvePhase(now, readUrlPhase(), validOverride(phaseOverride))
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
