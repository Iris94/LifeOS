import { useUiStore } from '@/stores/ui-store'

export interface Clarification {
  agent_slug: string
  question: string
  title: string
}

/** Open the main chat with the asking agent active (entry clarifications). */
export function openClarification(clarification: Clarification): void {
  const state = useUiStore.getState()
  state.setChatModify(null)
  state.setChatClarify({
    agentSlug: clarification.agent_slug,
    question: clarification.question,
    title: clarification.title,
  })
  state.setChatAgent(clarification.agent_slug)
  state.setChatOpen(true)
}
