import { NeuroBubble } from '@/components/agent/NeuroBubble'
import { useUiStore } from '@/stores/ui-store'

/**
 * Narrow right-hand column reserved for Neuro (desktop only): 6rem, 8rem from
 * 1920px and never wider, so all other width goes to the content. The avatar
 * sits at its left edge; AgentInfoLink renders straight into this positioned
 * aside and opens its message bubble to the left, over the content.
 * (On phones the same bubble lives in the header — see NeuroBubble.)
 */
export function AgentColumn() {
  const chatOpen = useUiStore((state) => state.chatOpen)

  // While the chat is open, Neuro's avatar heads the overlay's right
  // panel (above the sub-agent indicators) — one avatar, not two.
  if (chatOpen) return null

  return (
    <aside
      aria-label="Neuro"
      className="laptop:block relative z-40 hidden w-24 shrink-0 pt-3 min-[120rem]:w-32"
    >
      <NeuroBubble avatarClassName="size-24 min-[120rem]:size-28" />
    </aside>
  )
}
