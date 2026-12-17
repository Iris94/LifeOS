/**
 * These cards sit inside a half-width panel, so they follow the panel, not
 * the screen: as many per row as fit at the minimum width, up to the limit.
 */

/** Compact cards: at least 13rem each, never more than three in a row. */
export const PROVIDER_GRID_CLASS =
  'mt-3 grid gap-4 grid-cols-[repeat(auto-fill,minmax(min(100%,max(13rem,(100%_-_2rem)/3)),1fr))]'

/** Wide cards: at least 24rem each, never more than two in a row. */
export const AGENT_GRID_CLASS =
  'mt-3 grid gap-4 grid-cols-[repeat(auto-fill,minmax(min(100%,max(24rem,(100%_-_1rem)/2)),1fr))]'
