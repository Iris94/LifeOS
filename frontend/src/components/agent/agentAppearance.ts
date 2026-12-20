import type { CSSProperties } from 'react'

/**
 * Agent colours: the assignable keys map onto the theme's chart tokens
 * (--chart-1..6), so a colour follows the day/night palettes like every
 * other token. Gold is deliberately not assignable — it belongs to Neuro.
 * Null means no colour (the plain light-grey card).
 */
export const AGENT_COLOR_KEYS = ['orange', 'teal', 'amber', 'violet', 'rose', 'blue'] as const

export type AgentColor = (typeof AGENT_COLOR_KEYS)[number]

export const AGENT_COLOR_OPTIONS: { key: AgentColor; label: string; value: string }[] = [
  { key: 'orange', label: 'Orange', value: 'var(--chart-1)' },
  { key: 'teal', label: 'Teal', value: 'var(--chart-2)' },
  { key: 'amber', label: 'Amber', value: 'var(--chart-3)' },
  { key: 'violet', label: 'Violet', value: 'var(--chart-4)' },
  { key: 'rose', label: 'Rose', value: 'var(--chart-5)' },
  { key: 'blue', label: 'Blue', value: 'var(--chart-6)' },
]

const COLOR_VALUES: Record<AgentColor, string> = Object.fromEntries(
  AGENT_COLOR_OPTIONS.map((option) => [option.key, option.value]),
) as Record<AgentColor, string>

/** The CSS colour value for a key (a theme token), or null when unset. */
export function agentColorValue(key: AgentColor | null | undefined): string | null {
  return key ? COLOR_VALUES[key] : null
}

/**
 * Agent card wash: much stronger than the workout tint — the agent colour
 * is laid over the standard card gradient from the top corner and fades
 * out, so the card clearly belongs to that agent while text stays readable.
 */
export function agentCardStyle(
  key: AgentColor | null | undefined,
  isNeuro = false,
): CSSProperties | undefined {
  // Neuro's wash is always the theme gold, regardless of his (unset)
  // color_key — gold is his, never assignable to anyone else.
  const value = isNeuro ? 'var(--gold)' : agentColorValue(key)
  if (!value) return undefined
  return {
    backgroundImage: `linear-gradient(150deg, color-mix(in srgb, ${value} 44%, transparent) 0%, color-mix(in srgb, ${value} 20%, transparent) 55%, transparent 88%), var(--surface-card)`,
  }
}
