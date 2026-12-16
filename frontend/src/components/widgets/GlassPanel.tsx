import * as React from 'react'
import { cn } from '@/lib/utils'

type GlassPanelVariant = 'wrap' | 'card' | 'side' | 'pop'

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
 * Surface layers (Graphite & Gold): separation comes from the gradient, the
 * inset --highlight line and the soft shadow — never from coloured borders.
 * `wrap` is the most transparent layer (content wrapper), `card` the raised
 * card/chat surface, `side` the sidebar, `pop` the opaque dialog/popover
 * layer. All surfaces go through here; no per-component surface styles.
 * The tokens are gradients, so they need bg-(image:...): a plain
 * bg-(--surface-...) compiles to background-color and paints nothing. They
 * also need bg-origin-border, or the gradient repeats under the border and its
 * dark end shows as a line along the top edge.
 */
const VARIANTS: Record<GlassPanelVariant, string> = {
  wrap: 'rounded-[14px] border border-(--edge) bg-origin-border bg-(image:--surface-wrap) shadow-[var(--highlight)] backdrop-blur-[3px]',
  card: 'rounded-[10px] border border-(--edge) bg-origin-border bg-(image:--surface-card) shadow-[var(--highlight),var(--shadow-card)]',
  side: 'rounded-[12px] border border-(--edge) bg-origin-border bg-(image:--surface-side) shadow-[var(--highlight)] backdrop-blur-[3px]',
  pop: 'rounded-[12px] border border-(--edge) bg-origin-border bg-(image:--surface-pop) shadow-[var(--highlight),var(--shadow-pop)]',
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
