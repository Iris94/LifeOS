import * as React from 'react'
import { cn } from '@/lib/utils'

type GlassPanelVariant = 'wrap' | 'card' | 'table' | 'side' | 'pop'

interface GlassPanelProps extends React.HTMLAttributes<HTMLElement> {
  as?: 'section' | 'div' | 'aside' | 'nav'
  variant?: GlassPanelVariant
  padding?: 'none' | 'sm' | 'md' | 'lg'
}

const PADDING = {
  none: '',
  sm: 'p-4',
  md: 'p-5',
  lg: 'p-6',
} as const

/*
 * Surface layers (Obsidian & Bronze): separation comes from the gradient, the
 * inset --highlight line — never from coloured borders. A drop shadow means
 * "you can click this", so only CardButton and AddCardButton have one, plus
 * `pop`, which really floats above the page.
 * `wrap` is the most transparent layer (content wrapper), `card` the
 * card/chat surface, `table` the DataTable (firmer by day), `side` the sidebar, `pop` the opaque dialog/popover
 * layer. All surfaces go through here; no per-component surface styles.
 * The tokens are gradients, so they paint through the bg-surface-*
 * utilities (registered with @utility in styles/utilities.css): a plain
 * bg-(--surface-...) would compile to background-color and paint nothing.
 * They also need bg-origin-border, or the gradient repeats under the
 * border and its dark end shows as a line along the top edge.
 */
const VARIANTS: Record<GlassPanelVariant, string> = {
  // Blurs are desktop-only: below laptop the translucent surfaces keep
  // their gradients but drop backdrop-filter (major mobile GPU cost).
  wrap: 'rounded-panel border border-edge bg-origin-border bg-surface-wrap shadow-highlight backdrop-blur-[3px] max-laptop:backdrop-blur-none',
  card: 'rounded-chat border border-edge bg-origin-border bg-surface-card shadow-highlight',
  table: 'rounded-chat border border-table-line bg-origin-border bg-surface-table shadow-highlight',
  side: 'rounded-nav border border-edge bg-origin-border bg-surface-side shadow-highlight backdrop-blur-[3px] max-laptop:backdrop-blur-none',
  pop: 'rounded-nav border border-edge bg-origin-border bg-surface-pop shadow-raised-pop',
}

export function GlassPanel({
  as: Tag = 'div',
  variant = 'card',
  padding = 'md',
  className,
  children,
  ...props
}: GlassPanelProps) {
  return (
    <Tag className={cn(VARIANTS[variant], PADDING[padding], className)} {...props}>
      {children}
    </Tag>
  )
}
