import { AgentInfoLink } from '@/components/agent/AgentInfoLink'
import { useBriefingQuery } from '@/features/dashboard/api'
import { useDayPhase } from '@/hooks/useDayPhase'
import { formatTime } from '@/lib/format'
import { useUiStore } from '@/stores/ui-store'

/**
 * Narrow right-hand column reserved for Neuro (desktop only): 6rem, 8rem from
 * 1920px and never wider, so all other width goes to the content. The avatar
 * sits at its left edge; AgentInfoLink renders straight into this positioned
 * aside and opens its message bubble to the left, over the content.
 */
export function AgentColumn() {
  const { greeting, now } = useDayPhase()
  const briefingQuery = useBriefingQuery()
  const agentMessage = useUiStore((state) => state.agentMessage)
  const agentMessageAt = useUiStore((state) => state.agentMessageAt)
  const agentPendingAt = useUiStore((state) => state.agentPendingAt)
  const agentPendingLabel = useUiStore((state) => state.agentPendingLabel)

  return (
    <aside
      aria-label="Neuro"
      className="relative z-20 hidden w-24 shrink-0 pt-3 lg:block min-[120rem]:w-32"
    >
      <AgentInfoLink
        avatarClassName="size-24 min-[120rem]:size-28"
        pendingId={agentPendingAt}
        pendingLabel={agentPendingLabel ?? undefined}
        messageId={agentMessageAt ?? 'briefing'}
        // The greeting opens the briefing only, not every chat reply.
        title={agentMessage === null ? `${greeting}.` : ''}
        message={agentMessage ?? briefingQuery.data?.message ?? ''}
        timeLabel={formatTime(now)}
        state={briefingQuery.isPending ? 'thinking' : 'idle'}
      />
    </aside>
  )
}
