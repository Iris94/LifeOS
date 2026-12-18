import type { ComponentProps } from 'react'

import { cn } from '@/lib/utils'

/**
 * The one inline error line: gold-text small text with role="alert".
 * Layout classes (margins, grid spans) come through className.
 */
export function InlineError({ className, children, ...props }: ComponentProps<'p'>) {
  return (
    <p role="alert" className={cn('text-sm text-gold-text', className)} {...props}>
      {children}
    </p>
  )
}
