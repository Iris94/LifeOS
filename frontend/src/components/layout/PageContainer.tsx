import type { HTMLAttributes } from 'react'
import { cn } from '@/lib/utils'

interface PageContainerProps extends HTMLAttributes<HTMLDivElement> {
  children: React.ReactNode
}

/**
 * Permanent wrapper for every secondary route (Settings, Health, ...):
 * fills 100% width and the full remaining height above the ChatDock,
 * scrolls internally, and uses the firm HUD surface like the sidebar
 * and InfoLink header. Secondary routes never add a big page <h1> —
 * the active sidebar item already shows where the user is.
 */
export function PageContainer({ className, children, ...props }: PageContainerProps) {
  return (
    <div
      className={cn(
        'h-full w-full overflow-y-auto rounded-2xl border border-(--accent)/25 bg-(--surface-firm) p-4 shadow-[var(--shadow-panel)] backdrop-blur-md sm:p-5',
        className,
      )}
      {...props}
    >
      {children}
    </div>
  )
}
