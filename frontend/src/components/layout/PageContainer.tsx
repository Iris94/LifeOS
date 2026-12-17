import type { HTMLAttributes } from 'react'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { cn } from '@/lib/utils'

interface PageContainerProps extends HTMLAttributes<HTMLDivElement> {
  /** Lay the page sections out on a 12-column grid (callers pass whole
   * Tailwind column classes such as `col-span-12 laptop:col-span-6`). */
  grid?: boolean
  children: React.ReactNode
}

/**
 * Permanent wrapper for every secondary route (Settings, Body, ...):
 * fills 100% width and the full height under the header, scrolls
 * internally (the bottom padding on desktop lets the last item scroll clear
 * of the floating chat), and uses the transparent wrap surface layer.
 * Secondary routes never add a big page <h1> — the active sidebar item
 * already shows where the user is.
 */
export function PageContainer({ grid, className, children, ...props }: PageContainerProps) {
  return (
    <GlassPanel
      variant="wrap"
      padding="none"
      className={cn(
        'col-span-full h-full w-full overflow-y-auto p-5 laptop:pb-32',
        grid && 'grid grid-cols-12 content-start gap-x-8 gap-y-8',
        className,
      )}
      {...props}
    >
      {children}
    </GlassPanel>
  )
}
