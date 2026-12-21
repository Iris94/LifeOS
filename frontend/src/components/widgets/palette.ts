/**
 * The identity palette (DESIGN_SPEC 4.5): the only colours an agent or a
 * workout may wear. Values are theme tokens (`--tag-*` in theme.css), so
 * each follows day and night. Keys are the stored `color_key` values and
 * are never renamed; labels name the industrial tone.
 */
export const PALETTE = [
  { key: 'amber', label: 'Brass' },
  { key: 'orange', label: 'Rust' },
  { key: 'red', label: 'Oxide' },
  { key: 'rose', label: 'Mauve' },
  { key: 'violet', label: 'Slate violet' },
  { key: 'blue', label: 'Steel' },
  { key: 'teal', label: 'Patina' },
  { key: 'green', label: 'Moss' },
  { key: 'yellow', label: 'Sand' },
  { key: 'slate', label: 'Iron' },
] as const

export type PaletteKey = (typeof PALETTE)[number]['key']

export interface PaletteOption<K extends string> {
  key: K
  label: string
  value: string
}

export function paletteValue(key: PaletteKey): string {
  return `var(--tag-${key})`
}

/** Picker options for a stored key set, in palette order. `alias` maps a
 * stored key that predates the palette onto a palette colour. */
export function paletteOptions<K extends string>(
  keys: readonly K[],
  alias: Partial<Record<K, PaletteKey>> = {},
): PaletteOption<K>[] {
  const swatch = (key: K) => PALETTE.find((entry) => entry.key === (alias[key] ?? key))
  return PALETTE.flatMap((entry) => {
    const key = keys.find((candidate) => swatch(candidate)?.key === entry.key)
    return key ? [{ key, label: entry.label, value: paletteValue(entry.key) }] : []
  })
}
