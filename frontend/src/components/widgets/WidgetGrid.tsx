import * as React from 'react'
import { cn } from '@/lib/utils'

// Literal class maps: Tailwind cannot see dynamically composed class names.
const COLS = {
  1: 'grid-cols-1',
  2: 'grid-cols-1 md:grid-cols-2',
  3: 'grid-cols-1 md:grid-cols-2 xl:grid-cols-3',
  4: 'grid-cols-1 sm:grid-cols-2 xl:grid-cols-4',
  12: 'grid-cols-1 md:grid-cols-6 xl:grid-cols-12',
} as const

const GAP = {
  sm: 'gap-3',
  md: 'gap-5',
  lg: 'gap-6',
} as const

interface WidgetGridProps {
  cols?: keyof typeof COLS
  gap?: 'sm' | 'md' | 'lg'
  className?: string
  children: React.ReactNode
}

export function WidgetGrid({ cols = 3, gap = 'md', className, children }: WidgetGridProps) {
  return <div className={cn('grid w-full', COLS[cols], GAP[gap], className)}>{children}</div>
}
