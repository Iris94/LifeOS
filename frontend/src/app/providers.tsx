import { useLayoutEffect, type ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { TooltipProvider } from '@/components/ui/tooltip'
import { DayPhaseContext, useComputedDayPhase } from '@/hooks/useDayPhase'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
    },
  },
})

/**
 * Applies the current phase to <html>: `data-phase="day|night"` selects the
 * CSS palette, and the `dark` class enables shadcn `dark:` variants at night.
 */
export function DayPhaseProvider({ children }: { children: ReactNode }) {
  const { phase, greeting, now } = useComputedDayPhase()

  useLayoutEffect(() => {
    document.documentElement.dataset.phase = phase
    document.documentElement.classList.toggle('dark', phase === 'night')
  }, [phase])

  return (
    <DayPhaseContext.Provider value={{ phase, greeting, now }}>{children}</DayPhaseContext.Provider>
  )
}

export function Providers({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>
      <DayPhaseProvider>
        <TooltipProvider>{children}</TooltipProvider>
      </DayPhaseProvider>
    </QueryClientProvider>
  )
}
