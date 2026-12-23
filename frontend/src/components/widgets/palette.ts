/**
 * The identity palette (DESIGN_SPEC 4.5): the only colours an agent, a
 * workout or a project may wear. Values are theme tokens (`--tag-*` in theme.css), so
 * each follows day and night. Keys are the stored `color_key` values and
 * are never renamed; labels name the industrial tone.
 */
export const PALETTE = [
  { key: 'amber', label: 'Brass' },
  { key: 'orange', label: 'Rust' },
  { key: 'clay', label: 'Clay' },
  { key: 'red', label: 'Oxide' },
  { key: 'wine', label: 'Garnet' },
  { key: 'rose', label: 'Mauve' },
  { key: 'violet', label: 'Slate violet' },
  { key: 'cobalt', label: 'Cobalt' },
  { key: 'blue', label: 'Steel' },
  { key: 'petrol', label: 'Petrol' },
  { key: 'teal', label: 'Patina' },
  { key: 'pine', label: 'Pine' },
  { key: 'green', label: 'Moss' },
  { key: 'olive', label: 'Olive' },
  { key: 'yellow', label: 'Sand' },
  { key: 'slate', label: 'Iron' },
] as const

export type PaletteKey = (typeof PALETTE)[number]['key']

export const PALETTE_KEYS = PALETTE.map((entry) => entry.key) as [PaletteKey, ...PaletteKey[]]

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
