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

/**
 * Base wrapper for every panel: translucent card surface, border and shadow.
 * The strong variant uses the firm HUD surface (--surface-firm) with backdrop
 * blur, matching the sidebar, InfoLink header and chat dialog.
 */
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
        variant === 'strong' ? 'bg-(--surface-firm) backdrop-blur-md' : 'bg-(--glass-bg)',
        PADDING[padding],
        className,
      )}
      {...props}
    >
      {children}
    </Tag>
  )
}
