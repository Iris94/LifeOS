import type { ReactNode } from 'react'

interface PageSectionProps {
  title: string
  /** Shown at the right end of the title row. */
  action?: ReactNode
  className?: string
  children?: ReactNode
}

/**
 * One titled section of a secondary page: a <section> named by its title,
 * with the small monospace heading (the theme's uppercase styling comes from
 * .section-label). Column classes come from the caller, never built here.
 */
export function PageSection({ title, action, className, children }: PageSectionProps) {
  return (
    <section aria-label={title} className={className}>
      <div className="flex h-10 items-center justify-between gap-3">
        <h2 className="section-label">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}
