import type { CSSProperties } from 'react'
import { facetCardStyle } from '@/components/widgets/facet'
import { paletteOptions } from '@/components/widgets/palette'

/**
 * Agent colours: the assignable keys map onto the theme's identity tags
 * (--tag-*), so a colour follows the day/night palettes like every other
 * token. The keys are stored and never renamed; only labels follow the
 * palette. Gold is deliberately not assignable — it belongs to Neuro.
 * Null means no colour (the plain light-grey card).
 */
export const AGENT_COLOR_KEYS = ['orange', 'teal', 'amber', 'violet', 'rose', 'blue'] as const

export type AgentColor = (typeof AGENT_COLOR_KEYS)[number]

/** The agent picker: the palette colours the stored agent keys allow. */
export const AGENT_COLOR_OPTIONS = paletteOptions(AGENT_COLOR_KEYS)

const COLOR_VALUES: Record<AgentColor, string> = Object.fromEntries(
  AGENT_COLOR_OPTIONS.map((option) => [option.key, option.value]),
) as Record<AgentColor, string>

/** The CSS colour value for a key (a theme token), or null when unset. */
export function agentColorValue(key: AgentColor | null | undefined): string | null {
  return key ? COLOR_VALUES[key] : null
}

/** Agent card: the darker facet of the card wears the agent colour. */
export function agentCardStyle(
  key: AgentColor | null | undefined,
  isNeuro = false,
): CSSProperties | undefined {
  // Neuro's facet is always the theme gold, regardless of his (unset)
  // color_key — gold is his, never assignable to anyone else.
  const value = isNeuro ? 'var(--gold)' : agentColorValue(key)
  return facetCardStyle(value)
}
