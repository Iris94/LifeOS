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
 * Fixed header inside the same centered max-width container as the main
 * region. On desktop it contains only the Neuro dialog box (the logo lives
 * at the top of the sidebar); below lg it shows the logo/date (and the
 * greeting line on mobile).
 */
export function AppHeader() {
  const { greeting, now } = useDayPhase()
  const briefingQuery = useBriefingQuery()
  const agentMessage = useUiStore((state) => state.agentMessage)

  const message = agentMessage ?? briefingQuery.data?.message ?? ''

  return (
    <header className="relative z-10 shrink-0">
      <div className={cn(CONTENT_CONTAINER_CLASS, 'flex items-center gap-4 pt-4')}>
        {/* Logo/date: mobile and tablet only (desktop logo is in the sidebar). */}
        <div className="flex items-center gap-3 lg:hidden">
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
            <p className="mt-0.5 text-[13px] leading-tight text-(--text-muted)">
              {formatLongDate(now)}
            </p>
            <p className="mt-0.5 text-sm text-(--text-muted) md:hidden">{greeting}.</p>
          </div>
        </div>

        {/* Neuro dialog box (desktop) */}
        <div className="ml-auto hidden w-full max-w-[600px] min-w-0 lg:block">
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
    </header>
  )
}
