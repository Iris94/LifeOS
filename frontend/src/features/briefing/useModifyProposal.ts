import { useAgentsQuery } from '@/features/settings/api'
import { useUiStore } from '@/stores/ui-store'
import type { AgentProposal } from './schemas'

/** Neuro's opening message in a fresh Modify chat: what the proposal
 * is right now, then the question. Deterministic from the proposal
 * row itself - no LLM call spent on presentation. */
function presentationText(proposal: AgentProposal, agentName: string): string {
  const lines: string[] = [`Let's revise this proposal: ${proposal.title}`]
  if (proposal.rationale) lines.push(proposal.rationale)
  const { payload } = proposal
  const exercises = payload.exercises
  if (typeof payload.question === 'string') {
    lines.push(`Question: ${payload.question}`)
  } else if (typeof payload.name === 'string' && Array.isArray(exercises)) {
    const names = exercises
      .map((ex) => (ex !== null && typeof ex === 'object' && 'name' in ex ? String(ex.name) : ''))
      .filter(Boolean)
    lines.push(`Workout: ${payload.name} - ${names.join(', ')}`)
  } else {
    const facts = ['title', 'amount', 'target_date', 'target_amount_bam', 'event_date']
      .filter((key) => payload[key] !== undefined && payload[key] !== null)
      .map((key) => `${key.replaceAll('_', ' ')}: ${String(payload[key])}`)
    if (facts.length > 0) lines.push(facts.join(' · '))
  }
  lines.push(`${agentName} proposed it and will do the revision. What would you like to change?`)
  return lines.join('\n')
}

/** Modify: fresh chat, clean slate. Neuro presents the proposal as it
 * stands and asks what to change; the proposing agent then revises it
 * server-side and the user accepts/rejects the revision in the chat. */
export function useModifyProposal() {
  const agentsQuery = useAgentsQuery()
  const setChatAgent = useUiStore((state) => state.setChatAgent)
  const setChatModify = useUiStore((state) => state.setChatModify)
  const setChatOpen = useUiStore((state) => state.setChatOpen)
  const setActiveConversationId = useUiStore((state) => state.setActiveConversationId)
  const clearChatMessages = useUiStore((state) => state.clearChatMessages)
  const appendChatMessage = useUiStore((state) => state.appendChatMessage)

  return (proposal: AgentProposal) => {
    const agent = agentsQuery.data?.find((candidate) => candidate.id === proposal.agent_id)
    setChatAgent('neuro')
    setActiveConversationId(crypto.randomUUID())
    clearChatMessages()
    setChatModify({
      proposalId: proposal.id,
      title: proposal.title,
      agentSlug: agent?.slug ?? 'neuro',
      kind: proposal.kind,
      payload: proposal.payload,
    })
    setChatOpen(true)
    appendChatMessage('agent', presentationText(proposal, agent?.name ?? 'the agent'), 'neuro')
  }
}
