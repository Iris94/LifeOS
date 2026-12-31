import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { getTimes } from 'suncalc'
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

export interface SunCoords {
  lat: number
  lng: number
}

/**
 * Fallback location when the browser has not (yet) granted geolocation:
 * Sarajevo, matching the backend's fixed Europe/Sarajevo day boundary.
 * The automatic phase then still tracks the seasons (winter sunset
 * ~16:30, summer ~20:30) instead of a fixed 06:00-18:00 window.
 */
export const FALLBACK_SUN_COORDS: SunCoords = { lat: 43.8563, lng: 18.4131 }

/**
 * Automatic phase from the sun itself: day from sunrise to sunset at
 * `coords` on `date`'s day (computed locally with SunCalc — no API
 * call, works offline). The polar case (sun never rises/sets) falls
 * back to the fixed-hour rule.
 */
export function getPhaseForSun(date: Date, coords: SunCoords): DayPhase {
  const { sunrise, sunset } = getTimes(date, coords.lat, coords.lng)
  if (
    !sunrise ||
    !sunset ||
    Number.isNaN(sunrise.getTime()) ||
    Number.isNaN(sunset.getTime())
  ) {
    return getPhaseForHour(date.getHours())
  }
  return date >= sunrise && date < sunset ? 'day' : 'night'
}

const SUN_COORDS_KEY = 'lifeos-sun-coords'
const SUN_COORDS_FAILED_KEY = 'lifeos-sun-coords-failed-at'
/** Cached coordinates (and a denied/failed prompt) are refreshed weekly. */
const SUN_COORDS_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000

interface StoredSunCoords extends SunCoords {
  at: number
}

function loadStoredSunCoords(): StoredSunCoords | null {
  try {
    const raw = window.localStorage.getItem(SUN_COORDS_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as Partial<StoredSunCoords>
    const { lat, lng } = parsed
    if (
      typeof lat !== 'number' ||
      typeof lng !== 'number' ||
      !Number.isFinite(lat) ||
      !Number.isFinite(lng) ||
      lat < -90 ||
      lat > 90 ||
      lng < -180 ||
      lng > 180
    ) {
      return null
    }
    return { lat, lng, at: typeof parsed.at === 'number' ? parsed.at : 0 }
  } catch {
    return null
  }
}

function sunCoordsPromptFailedRecently(): boolean {
  try {
    const at = Number(window.localStorage.getItem(SUN_COORDS_FAILED_KEY) ?? 0)
    return at > 0 && Date.now() - at < SUN_COORDS_MAX_AGE_MS
  } catch {
    return false
  }
}

/**
 * Ask the browser for its location once when there are no fresh cached
 * coordinates, and cache the fix for a week. Denial/failure is also
 * remembered for a week so the prompt does not return on every load;
 * until a fix exists the Sarajevo fallback drives the phase.
 */
function requestSunCoords(onCoords: (coords: SunCoords) => void) {
  if (!('geolocation' in navigator)) return
  const stored = loadStoredSunCoords()
  if (stored && Date.now() - stored.at < SUN_COORDS_MAX_AGE_MS) return
  if (sunCoordsPromptFailedRecently()) return
  navigator.geolocation.getCurrentPosition(
    (position) => {
      const coords: SunCoords = {
        lat: position.coords.latitude,
        lng: position.coords.longitude,
      }
      try {
        window.localStorage.setItem(
          SUN_COORDS_KEY,
          JSON.stringify({ ...coords, at: Date.now() }),
        )
        window.localStorage.removeItem(SUN_COORDS_FAILED_KEY)
      } catch {
        // Cache unavailable: coords still apply for this session.
      }
      onCoords(coords)
    },
    () => {
      try {
        window.localStorage.setItem(SUN_COORDS_FAILED_KEY, String(Date.now()))
      } catch {
        // Ignore storage failures.
      }
    },
    { timeout: 8000, maximumAge: 0 },
  )
}

export function getGreetingForPhase(phase: DayPhase): string {
  return GREETINGS[phase]
}

export function isDayPhase(value: string | null): value is DayPhase {
  return value === 'day' || value === 'night'
}

/**
 * Resolution priority:
 * 1. URL `?phase=day|night` 2. store override 3. automatic from the sun
 * at `coords` (browser geolocation when available, Sarajevo fallback).
 */
export function resolvePhase(
  date: Date,
  urlPhase: DayPhase | null,
  storeOverride: DayPhase | null,
  coords: SunCoords = FALLBACK_SUN_COORDS,
): DayPhase {
  return urlPhase ?? storeOverride ?? getPhaseForSun(date, coords)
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
  // Cached browser coordinates when present (even stale — the weekly
  // refresh below replaces them), otherwise the Sarajevo fallback.
  const [sunCoords, setSunCoords] = useState<SunCoords>(
    () => loadStoredSunCoords() ?? FALLBACK_SUN_COORDS,
  )

  const refresh = useCallback(() => setNow(new Date()), [])

  useEffect(() => {
    const interval = window.setInterval(refresh, 60_000)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      window.clearInterval(interval)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [refresh])

  useEffect(() => {
    requestSunCoords(setSunCoords)
  }, [])

  const phase = resolvePhase(now, readUrlPhase(), validOverride(phaseOverride), sunCoords)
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
