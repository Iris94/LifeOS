import type { CSSProperties, ReactNode } from 'react'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { cn } from '@/lib/utils'

interface CardProps {
  title: ReactNode
  /** Small element at the right of the title row (slug, status, …). */
  badge?: ReactNode
  /** Small mono rows under the title. */
  lines?: string[]
  /** Pinned to the bottom of the card, below the children. */
  footer?: ReactNode
  /** When set, the card shows the CoreLoader overlay with this label. */
  busyLabel?: string
  className?: string
  style?: CSSProperties
  children?: ReactNode
}

/**
 * The one card surface (GlassPanel `card` variant): a title row, optional
 * mono lines, free-form children and an optional footer pinned to the
 * bottom. Cards are built in a loop by the caller; actions send the row id.
 */
export function Card({ title, badge, lines, footer, busyLabel, className, style, children }: CardProps) {
  return (
    <GlassPanel
      variant="card"
      padding="md"
      style={style}
      className={cn('relative flex h-full flex-col gap-3', className)}
    >
      <div className="flex items-baseline justify-between gap-2">
        <p className="font-heading min-w-0 truncate text-base font-semibold tracking-[0.02em] text-text">
          {title}
        </p>
        {badge}
      </div>

      {lines?.map((line, index) => (
        <p
          key={index}
          className="truncate font-mono text-[11px] text-text-muted"
          title={line}
        >
          {line}
        </p>
      ))}

      {children}

      {footer && <div className="mt-auto">{footer}</div>}

      {busyLabel && <CoreLoader label={busyLabel} />}
    </GlassPanel>
  )
}
