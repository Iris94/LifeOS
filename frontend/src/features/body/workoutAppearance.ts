import type { CSSProperties } from 'react'
import {
  Activity,
  Bike,
  Dumbbell,
  Flame,
  Footprints,
  Mountain,
  Target,
  Timer,
  Zap,
  type LucideIcon,
} from 'lucide-react'
import type { WorkoutColor, WorkoutIcon } from './schemas'

/**
 * The one place workout colours and icons become pixels: the editor
 * pickers, the template cards and the history table all read from here,
 * so a key always looks the same everywhere it appears.
 */

export const WORKOUT_COLOR_HEX: Record<WorkoutColor, string> = {
  gold: '#b8914a',
  red: '#c25b4e',
  orange: '#d17b3f',
  yellow: '#c2a63b',
  green: '#5e9c67',
  teal: '#3f8f8a',
  blue: '#4e7fb8',
  violet: '#7763b8',
  rose: '#c06a8a',
  slate: '#7a828e',
}

export const WORKOUT_COLOR_OPTIONS: { key: WorkoutColor; label: string; hex: string }[] = (
  Object.entries(WORKOUT_COLOR_HEX) as [WorkoutColor, string][]
).map(([key, hex]) => ({ key, label: key[0].toUpperCase() + key.slice(1), hex }))

export const WORKOUT_ICONS: Record<WorkoutIcon, LucideIcon> = {
  dumbbell: Dumbbell,
  flame: Flame,
  timer: Timer,
  pulse: Activity,
  footprints: Footprints,
  bike: Bike,
  zap: Zap,
  target: Target,
  mountain: Mountain,
}

export const WORKOUT_ICON_OPTIONS: { key: WorkoutIcon; label: string; icon: LucideIcon }[] = [
  { key: 'dumbbell', label: 'Dumbbell', icon: Dumbbell },
  { key: 'flame', label: 'Flame', icon: Flame },
  { key: 'timer', label: 'Timer', icon: Timer },
  { key: 'pulse', label: 'Pulse', icon: Activity },
  { key: 'footprints', label: 'Footprints', icon: Footprints },
  { key: 'bike', label: 'Bike', icon: Bike },
  { key: 'zap', label: 'Zap', icon: Zap },
  { key: 'target', label: 'Target', icon: Target },
  { key: 'mountain', label: 'Mountain', icon: Mountain },
]

export function hexToRgba(hex: string, alpha: number): string {
  const red = Number.parseInt(hex.slice(1, 3), 16)
  const green = Number.parseInt(hex.slice(3, 5), 16)
  const blue = Number.parseInt(hex.slice(5, 7), 16)
  return `rgba(${red}, ${green}, ${blue}, ${alpha})`
}

export function workoutColorHex(key: WorkoutColor | null | undefined): string | null {
  return key ? WORKOUT_COLOR_HEX[key] : null
}

/**
 * Template card wash: the workout colour laid over the standard card
 * gradient (subtle — the card surface stays recognisable in both themes).
 */
export function workoutCardStyle(key: WorkoutColor | null | undefined): CSSProperties | undefined {
  const hex = workoutColorHex(key)
  if (!hex) return undefined
  return {
    backgroundImage: `linear-gradient(155deg, ${hexToRgba(hex, 0.18)}, ${hexToRgba(hex, 0.05)}), var(--surface-card)`,
  }
}

/** History cell wash for the Workout column (e.g. blue at ~15% → 4%). */
export function workoutCellStyle(key: WorkoutColor | null | undefined): CSSProperties | undefined {
  const hex = workoutColorHex(key)
  if (!hex) return undefined
  return {
    backgroundImage: `linear-gradient(90deg, ${hexToRgba(hex, 0.15)}, ${hexToRgba(hex, 0.04)})`,
  }
}

/**
 * The numeric-column wash: a light pass of the theme's primary (gold),
 * so day and night each tint with their own --gold.
 */
export const NUMERIC_CELL_STYLE: CSSProperties = {
  backgroundImage:
    'linear-gradient(90deg, color-mix(in srgb, var(--gold) 16%, transparent), color-mix(in srgb, var(--gold) 6%, transparent))',
}
