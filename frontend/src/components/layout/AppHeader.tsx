import { Skeleton } from '@/components/ui/skeleton'
import { AgentInfoLink } from '@/components/agent/AgentInfoLink'
import { TriangleMark } from '@/components/brand/TriangleMark'
import { useBriefingQuery } from '@/features/dashboard/api'
import { useDayPhase } from '@/hooks/useDayPhase'
import { formatLongDate, formatTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useUiStore } from '@/stores/ui-store'
import { MobileNav } from './MobileNav'
import { CONTENT_CONTAINER_CLASS } from './container'
import { NAV_GROUPS } from './nav-config'

/**
 * Fixed-height (rem), transparent header row: LIFE OS logo on the left at
 * every size, Neuro dialog on the right (desktop). The dialog is absolutely
 * positioned and overlaps the content below instead of pushing it down as
 * the message grows — the header keeps its height no matter what Neuro says.
 * Date/greeting lines show below lg.
 */
export function AppHeader() {
  const { greeting, now } = useDayPhase()
  const briefingQuery = useBriefingQuery()
  const agentMessage = useUiStore((state) => state.agentMessage)

  const message = agentMessage ?? briefingQuery.data?.message ?? ''

  return (
    <header className="relative z-20 shrink-0">
      <div
        className={cn(CONTENT_CONTAINER_CLASS, 'relative flex h-[6.5rem] items-center gap-4 lg:h-[9rem]')}
      >
        {/* Logo at every size; date/greeting only below lg. */}
        <div className="flex items-center gap-3">
          <MobileNav groups={NAV_GROUPS} />
          <div>
            <div className="flex items-center gap-2.5">
              <TriangleMark
                direction="down"
                variant="outline"
                size={18}
                className="shrink-0 text-(--gold-text)"
              />
              <p className="font-heading text-[20px] leading-tight font-semibold tracking-[0.24em] text-(--text)">
                LIFE OS
              </p>
            </div>
            <p className="mt-0.5 text-[13px] leading-tight text-(--text-muted) lg:hidden">
              {formatLongDate(now)}
            </p>
            <p className="mt-0.5 text-sm text-(--text-muted) md:hidden">{greeting}.</p>
          </div>
        </div>

        {/* Neuro dialog box (desktop): absolute overlay extending below the
            header over the content, so briefing text never shifts layout. */}
        <div className="pointer-events-none absolute inset-x-4 top-4 hidden sm:inset-x-6 lg:inset-x-8 lg:block">
          <div className="pointer-events-auto ml-auto w-full max-w-[600px]">
            {briefingQuery.isPending && !agentMessage ? (
              <div className="ml-auto w-80 max-w-full" aria-busy="true">
                <Skeleton className="ml-auto h-4 w-32 bg-(--secondary)" />
                <Skeleton className="mt-2 ml-auto h-4 w-72 bg-(--secondary)" />
              </div>
            ) : (
              <AgentInfoLink
                title={`${greeting}.`}
                message={message}
                timeLabel={formatTime(now)}
                state={briefingQuery.isPending ? 'thinking' : 'idle'}
              />
            )}
          </div>
        </div>
      </div>
    </header>
  )
}
