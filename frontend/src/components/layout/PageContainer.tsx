import type { HTMLAttributes } from 'react'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { cn } from '@/lib/utils'

interface PageContainerProps extends HTMLAttributes<HTMLDivElement> {
  children: React.ReactNode
}

/**
 * Permanent wrapper for every secondary route (Settings, Health, ...):
 * fills 100% width and the full remaining height above the ChatDock,
 * scrolls internally, and uses the transparent wrap surface layer.
 * Secondary routes never add a big page <h1> — the active sidebar item
 * already shows where the user is.
 */
export function PageContainer({ className, children, ...props }: PageContainerProps) {
  return (
    <GlassPanel
      variant="wrap"
      padding="none"
      className={cn('col-span-full h-full w-full overflow-y-auto p-5', className)}
      {...props}
    >
      {children}
    </GlassPanel>
  )
}
