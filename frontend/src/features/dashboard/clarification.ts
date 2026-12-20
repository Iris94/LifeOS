import { useUiStore } from '@/stores/ui-store'

export interface Clarification {
  agent_slug: string
  question: string
  title: string
}

/**
 * Open the main chat for an entry clarification. The conversation stays
 * with Neuro (the only chat surface); the asking agent is remembered in
 * the clarify context and Neuro delegates the answer turn back to it.
 */
export function openClarification(clarification: Clarification): void {
  const state = useUiStore.getState()
  state.setChatModify(null)
  state.setChatClarify({
    agentSlug: clarification.agent_slug,
    question: clarification.question,
    title: clarification.title,
  })
  state.setChatAgent('neuro')
  state.setChatOpen(true)
}
