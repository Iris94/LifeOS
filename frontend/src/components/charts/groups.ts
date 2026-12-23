import type { Slice } from './types'

export interface HuedGroup {
  title: string
  /** One industrial hue for the whole group (a theme token). */
  hue: string
  slices: Slice[]
}

/**
 * Colour by group (DESIGN_SPEC 5.1): the donut shows only the groups, each
 * in its own hue; the lists next to it carry the entries. What has not
 * happened yet stays next to its group, at half opacity.
 */
export function groupSlices(groups: readonly HuedGroup[]): Slice[] {
  return groups.flatMap(({ title, hue, slices }) =>
    [false, true].flatMap((expected) => {
      const value = slices
        .filter((slice) => Boolean(slice.expected) === expected)
        .reduce((sum, slice) => sum + slice.value, 0)
      if (value <= 0) return []
      return [
        {
          key: `${title}:${expected}`,
          label: expected ? `${title}, expected` : title,
          value,
          color: hue,
          expected,
        },
      ]
    }),
  )
}
