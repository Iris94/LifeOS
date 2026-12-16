/**
 * Compact cards: as many per row as fit, at no less than 13rem each; three
 * (4 of 12 columns) on very large screens.
 */
export const PROVIDER_GRID_CLASS =
  'mt-3 grid gap-4 grid-cols-[repeat(auto-fill,minmax(min(100%,13rem),1fr))] min-[150rem]:grid-cols-3'

/** Wide cards: one per row, two (6 of 12 columns) on very large screens. */
export const AGENT_GRID_CLASS = 'mt-3 grid grid-cols-1 gap-4 min-[150rem]:grid-cols-2'
