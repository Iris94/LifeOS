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
import { edgeBackground, facetCardStyle, flatTint } from '@/components/widgets/facet'
import { paletteOptions } from '@/components/widgets/palette'
import { workoutColorSchema, type WorkoutColor, type WorkoutIcon } from './schemas'

/**
 * The one place workout colours and icons become pixels: the editor
 * pickers, the template cards and the history table all read from here,
 * so a key always looks the same everywhere it appears.
 */

/** The workout picker: every palette colour. The stored key `gold`
 * predates the palette and shows as Brass (gold belongs to state and
 * action, never to an identity). */
export const WORKOUT_COLOR_OPTIONS = paletteOptions(workoutColorSchema.options, { gold: 'amber' })

const WORKOUT_COLOR_VALUES = Object.fromEntries(
  WORKOUT_COLOR_OPTIONS.map((option) => [option.key, option.value]),
) as Record<WorkoutColor, string>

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

export function workoutColorValue(key: WorkoutColor | null | undefined): string | null {
  return key ? WORKOUT_COLOR_VALUES[key] : null
}

/** Template card: the darker facet of the card wears the workout colour. */
export function workoutCardStyle(key: WorkoutColor | null | undefined): CSSProperties | undefined {
  return facetCardStyle(workoutColorValue(key))
}

/** History cell for the Workout column: a hard left edge in the colour. */
export function workoutCellStyle(key: WorkoutColor | null | undefined): CSSProperties | undefined {
  const value = workoutColorValue(key)
  return value ? { backgroundImage: edgeBackground(value) } : undefined
}

/**
 * The numeric-column tint: one flat pass of the theme's primary (gold),
 * so day and night each tint with their own --gold.
 */
export const NUMERIC_CELL_STYLE: CSSProperties = {
  backgroundImage: flatTint('var(--gold)', 12),
}
