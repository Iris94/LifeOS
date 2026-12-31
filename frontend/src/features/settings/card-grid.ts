/**
 * These cards sit inside a half-width panel, so they follow the panel, not
 * the screen: as many per row as fit at the minimum width, up to the limit.
 * Minimums are sized by content, not looks: a provider card's action row
 * (two labelled buttons + edit + delete) needs ~17rem before it stops
 * overflowing the card border at common panel widths, so narrow panels
 * get one card per row instead of squeezed pairs.
 */

/** Compact cards: at least 17rem each, never more than three in a row. */
export const PROVIDER_GRID_CLASS =
  'mt-3 grid gap-4 grid-cols-[repeat(auto-fill,minmax(min(100%,max(17rem,(100%_-_2rem)/3)),1fr))]'

/** Wide cards: at least 16rem each, never more than two in a row. */
export const AGENT_GRID_CLASS =
  'mt-3 grid gap-4 grid-cols-[repeat(auto-fill,minmax(min(100%,max(16rem,(100%_-_1rem)/2)),1fr))]'
