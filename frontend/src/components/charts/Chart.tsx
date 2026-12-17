import { lazy, Suspense } from 'react'
import { Skeleton } from '@/components/ui/skeleton'
import { cn } from '@/lib/utils'
import type { ChartProps } from './types'

// recharts is heavy, so it loads only where a chart is really shown.
const ChartCanvas = lazy(() => import('./ChartCanvas'))

const SIZE: Record<ChartProps['type'], string> = {
  line: 'h-72 w-full',
  area: 'h-72 w-full',
  donut: 'size-72 shrink-0 laptop:size-60 desktop:size-80',
}

/**
 * The one chart: pick a `type`, send the data. It draws straight on the
 * page, never inside a card, and brings its own loading state.
 */
export function Chart(props: ChartProps) {
  const size = cn(SIZE[props.type], props.className)
  return (
    <Suspense
      fallback={
        <Skeleton className={cn('bg-secondary', size, props.type === 'donut' && 'rounded-full')} />
      }
    >
      <ChartCanvas {...props} className={size} />
    </Suspense>
  )
}
