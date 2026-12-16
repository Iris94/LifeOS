import { BrainCircuit } from 'lucide-react'
import { Skeleton } from '@/components/ui/skeleton'
import { AgentInfoLink } from '@/components/agent/AgentInfoLink'
import { useBriefingQuery } from '@/features/dashboard/api'
import { useDayPhase } from '@/hooks/useDayPhase'
import { formatLongDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useUiStore } from '@/stores/ui-store'
import { MobileNav } from './MobileNav'
import { CONTENT_CONTAINER_CLASS } from './container'
import { NAV_GROUPS } from './nav-config'

/**
 * Fixed header inside the same centered max-width container as the main
 * region. On desktop it contains only the Neuro InfoLink block; below lg
 * it shows the logo/date (and the greeting line on mobile).
 */
export function AppHeader() {
  const { greeting, now } = useDayPhase()
  const briefingQuery = useBriefingQuery()
  const agentMessage = useUiStore((state) => state.agentMessage)

  const message = agentMessage ?? briefingQuery.data?.message ?? ''

  return (
    <header className="relative z-10 shrink-0">
      <div className={cn(CONTENT_CONTAINER_CLASS, 'flex items-center gap-4 pt-4')}>
        {/* Logo/date: mobile and tablet only (desktop header is Neuro-only). */}
        <div className="flex items-center gap-3 lg:hidden">
          <MobileNav groups={NAV_GROUPS} />
          <div className="flex items-center gap-3">
            <div
              aria-hidden="true"
              className="flex size-11 items-center justify-center rounded-[14px] border border-(--glass-border) bg-(--glass-bg-strong) text-(--accent)"
            >
              <BrainCircuit className="size-6" />
            </div>
            <div>
              <p className="text-lg leading-tight font-bold text-(--text)">Life OS</p>
              <p className="text-[13px] leading-tight text-(--text-faint)">{formatLongDate(now)}</p>
              <p className="mt-0.5 text-sm text-(--text-muted) md:hidden">{greeting}.</p>
            </div>
          </div>
        </div>

        {/* Neuro InfoLink block (desktop) */}
        <div className="ml-auto hidden w-full max-w-[680px] min-w-0 lg:block">
          {briefingQuery.isPending && !agentMessage ? (
            <div className="ml-auto w-80 max-w-full" aria-busy="true">
              <Skeleton className="ml-auto h-4 w-32 bg-(--glass-bg)" />
              <Skeleton className="mt-2 ml-auto h-4 w-72 bg-(--glass-bg)" />
            </div>
          ) : (
            <AgentInfoLink
              title={`${greeting}.`}
              message={message}
              state={briefingQuery.isPending ? 'thinking' : 'idle'}
            />
          )}
        </div>
      </div>
    </header>
  )
}
