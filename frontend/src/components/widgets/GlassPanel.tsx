import * as React from 'react'
import { cn } from '@/lib/utils'

interface GlassPanelProps extends React.HTMLAttributes<HTMLElement> {
  as?: 'section' | 'div' | 'aside' | 'nav'
  variant?: 'default' | 'strong'
  padding?: 'sm' | 'md' | 'lg'
}

const PADDING = {
  sm: 'p-4',
  md: 'p-5',
  lg: 'p-6',
} as const

/** Base wrapper for every panel: glass background, border and blur. */
export function GlassPanel({
  as: Tag = 'div',
  variant = 'default',
  padding = 'md',
  className,
  children,
  ...props
}: GlassPanelProps) {
  return (
    <Tag
      className={cn(
        'rounded-(--radius-panel) border border-(--glass-border) shadow-[var(--shadow-panel)]',
        variant === 'strong' ? 'bg-(--glass-bg-strong)' : 'bg-(--glass-bg)',
        PADDING[padding],
        className,
      )}
      {...props}
    >
      {children}
    </Tag>
  )
}
