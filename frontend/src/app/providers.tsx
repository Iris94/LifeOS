import { useLayoutEffect, type ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { TooltipProvider } from '@/components/ui/tooltip'
import { DayPhaseContext, useComputedDayPhase } from '@/hooks/useDayPhase'
import { useUiStore } from '@/stores/ui-store'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
    },
  },
})

/** Applies the current day phase to <html data-phase="..."> for the CSS palettes. */
export function DayPhaseProvider({ children }: { children: ReactNode }) {
  const { phase, greeting, now } = useComputedDayPhase()
  const themeMode = useUiStore((state) => state.themeMode)

  // Phase 0: every palette is dark, so all theme modes use the phase palette.
  const effectivePhase = phase

  useLayoutEffect(() => {
    document.documentElement.dataset.phase = effectivePhase
    document.documentElement.dataset.themeMode = themeMode
  }, [effectivePhase, themeMode])

  return (
    <DayPhaseContext.Provider value={{ phase: effectivePhase, greeting, now }}>
      {children}
    </DayPhaseContext.Provider>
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
