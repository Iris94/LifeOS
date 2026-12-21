import type { CSSProperties } from 'react'

/**
 * Identity facet (DESIGN_SPEC 5.2): a card that wears a colour paints its
 * darker facet (the bottom-right part of the 135deg card surface) in that
 * colour, mixed into the theme's `--facet-base` by `--facet-mix`. Muted text
 * on the card switches to `--text-on-facet-muted` so it stays readable over
 * the colour in both themes. Colour on a card is this facet, never a wash.
 */
export function facetBackground(color: string, surface = 'var(--surface-card)'): string {
  const tone = `color-mix(in oklab, ${color} var(--facet-mix), var(--facet-base))`
  return `linear-gradient(135deg, transparent 0 60%, ${tone} 60% 100%), ${surface}`
}

/** Style for a card that wears a colour (null: the plain card). */
export function facetCardStyle(color: string | null): CSSProperties | undefined {
  if (!color) return undefined
  return {
    backgroundImage: facetBackground(color),
    ['--text-muted' as string]: 'var(--text-on-facet-muted)',
  }
}

/** Table cells: a hard 3px edge on the left instead of a tint. */
export function edgeBackground(color: string): string {
  return `linear-gradient(90deg, ${color} 0 3px, transparent 3px)`
}

/** Table cells: one flat tint of a colour (no fade), as a background image so
 * it layers like the other cell styles. */
export function flatTint(color: string, percent: number): string {
  const tint = `color-mix(in srgb, ${color} ${percent}%, transparent)`
  return `linear-gradient(${tint}, ${tint})`
}

/** An identity colour pulled toward the text colour, so a name written in
 * it stays readable on bubbles and strips in both themes. */
export function identityText(color: string): string {
  return `color-mix(in oklab, ${color} 70%, var(--text))`
}
