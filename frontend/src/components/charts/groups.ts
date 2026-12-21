import type { Slice } from './types'

/** A donut names at most this many slices per group; the rest share one. */
export const GROUP_SLICE_LIMIT = 5

/** Share of the group hue per position in its list; the rest mixes into
 * the neutral --data-other, so smaller entries recede in both themes. */
const SHADE_STEPS = [100, 80, 64, 52, 42]
const REST_STEP = 34

export function shade(hue: string, index: number): string {
  const step = index < SHADE_STEPS.length ? SHADE_STEPS[index] : REST_STEP
  return step === 100 ? hue : `color-mix(in oklab, ${hue} ${step}%, var(--data-other))`
}

export interface HuedGroup {
  title: string
  /** One industrial hue for the whole list (a theme token). */
  hue: string
  slices: Slice[]
}

/**
 * Colour by group (DESIGN_SPEC 5.1): every list has its own hue and its
 * entries step down in shade in list order, so the donut reads as one block
 * per group. Past GROUP_SLICE_LIMIT a group's entries share one donut slice;
 * the lists still show every entry.
 */
export function paintGroups<G extends HuedGroup>(groups: G[]): { groups: G[]; donut: Slice[] } {
  const painted = groups.map((group) => ({
    ...group,
    slices: group.slices.map((slice, index) => ({ ...slice, color: shade(group.hue, index) })),
  }))
  const donut = painted.flatMap((group) => {
    const named = group.slices.slice(0, GROUP_SLICE_LIMIT)
    const rest = group.slices.slice(GROUP_SLICE_LIMIT)
    if (rest.length === 0) return named
    return [
      ...named,
      {
        key: `${group.title}__rest`,
        label: `${group.title}: everything else`,
        value: rest.reduce((sum, slice) => sum + slice.value, 0),
        color: shade(group.hue, GROUP_SLICE_LIMIT),
        expected: rest.every((slice) => slice.expected),
      },
    ]
  })
  return { groups: painted, donut }
}
