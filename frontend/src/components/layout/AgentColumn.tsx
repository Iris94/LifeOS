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
  const chatOpen = useUiStore((state) => state.chatOpen)
  const { now } = useDayPhase()
  const briefingQuery = useBriefingQuery()
  const agentMessage = useUiStore((state) => state.agentMessage)
  const agentMessageAt = useUiStore((state) => state.agentMessageAt)
  const agentPendingAt = useUiStore((state) => state.agentPendingAt)
  const agentPendingLabel = useUiStore((state) => state.agentPendingLabel)

  // While the chat is open, Neuro's avatar heads the overlay's right
  // panel (above the sub-agent indicators) — one avatar, not two.
  if (chatOpen) return null

  return (
    <aside
      aria-label="Neuro"
      className="laptop:block relative z-40 hidden w-24 shrink-0 pt-3 min-[120rem]:w-32"
    >
      <AgentInfoLink
        avatarClassName="size-24 min-[120rem]:size-28"
        // While the chat overlay is open, replies live in the thread —
        // the avatar bubble stays quiet instead of duplicating them.
        pendingId={chatOpen ? null : agentPendingAt}
        pendingLabel={agentPendingLabel ?? undefined}
        // No hardcoded greeting or canned text: the bubble shows only a
        // live chat reply or today's DB briefing (new generation reopens it).
        messageId={agentMessageAt ?? briefingQuery.data?.generatedAt ?? 'briefing'}
        title=""
        message={
          chatOpen
            ? ''
            : (agentMessage ??
              (briefingQuery.data &&
              !briefingQuery.data.message.startsWith('No new domain recommendations')
                ? briefingQuery.data.message
                : ''))
        }
        timeLabel={formatTime(now)}
        state={briefingQuery.isPending ? 'thinking' : 'idle'}
      />
    </aside>
  )
}
