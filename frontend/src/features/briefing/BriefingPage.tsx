import { useEffect, useRef, useState } from 'react'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { CardButton } from '@/components/widgets/CardButton'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { useBriefingQuery, useMarkEventsSeenMutation } from '@/features/dashboard/api'
import { useAgentsQuery } from '@/features/settings/api'
import { useUiStore } from '@/stores/ui-store'
import { formatDayMonth } from '@/lib/format'
import { useProposalsQuery } from './api'
import { KIND_LABELS } from './kinds'
import { ProposalModal } from './ProposalModal'
import type { AgentProposal } from './schemas'
import { InlineError } from '@/components/feedback/InlineError'

/**
 * Briefing: Neuro's digest of new domain events, plus the pending
 * proposals waiting for a yes/no. Opening the page is what counts as
 * seeing the events (they are marked seen here, which clears the
 * sidebar badge). Reports, documents and manual job runs stay internal
 * (CLI/API) — this page is only the decision inbox.
 */
/** Neuro's opening message in a fresh Modify chat: what the proposal
 * is right now, then the question. Deterministic from the proposal
 * row itself — no LLM call spent on presentation. */
function presentationText(proposal: AgentProposal, agentName: string): string {
  const lines: string[] = [`Let's revise this proposal: ${proposal.title}`]
  if (proposal.rationale) lines.push(proposal.rationale)
  const payload = proposal.payload as Record<string, unknown>
  const exercises = payload.exercises
  if (typeof payload.question === 'string') {
    lines.push(`Question: ${payload.question}`)
  } else if (typeof payload.name === 'string' && Array.isArray(exercises)) {
    const names = exercises
      .map((ex) =>
        ex !== null && typeof ex === 'object' && 'name' in ex ? String(ex.name) : '',
      )
      .filter(Boolean)
    lines.push(`Workout: ${payload.name} — ${names.join(', ')}`)
  } else {
    const facts = ['title', 'amount', 'target_date', 'target_amount_bam', 'event_date']
      .filter((key) => payload[key] !== undefined && payload[key] !== null)
      .map((key) => `${key.replaceAll('_', ' ')}: ${String(payload[key])}`)
    if (facts.length > 0) lines.push(facts.join(' · '))
  }
  lines.push(
    `${agentName} proposed it and will do the revision. What would you like to change?`,
  )
  return lines.join('\n')
}

export function BriefingPage() {
  const briefingQuery = useBriefingQuery()
  const proposalsQuery = useProposalsQuery('pending')
  const markSeenMutation = useMarkEventsSeenMutation()
  const [selected, setSelected] = useState<AgentProposal | null>(null)
  const seenKeyRef = useRef<string | null>(null)
  const agentsQuery = useAgentsQuery()
  const setChatAgent = useUiStore((state) => state.setChatAgent)
  const setChatModify = useUiStore((state) => state.setChatModify)
  const setChatOpen = useUiStore((state) => state.setChatOpen)
  const setActiveConversationId = useUiStore((state) => state.setActiveConversationId)
  const clearChatMessages = useUiStore((state) => state.clearChatMessages)
  const appendChatMessage = useUiStore((state) => state.appendChatMessage)

  /** Modify: fresh chat, clean slate. Neuro presents the proposal as it
   * stands and asks what to change; the proposing agent then revises it
   * server-side and the user accepts/rejects the revision in the chat. */
  const openModify = (proposal: AgentProposal) => {
    const slug = agentsQuery.data?.find((agent) => agent.id === proposal.agent_id)?.slug ?? 'neuro'
    const agentName =
      agentsQuery.data?.find((agent) => agent.id === proposal.agent_id)?.name ?? 'the agent'
    setChatAgent('neuro')
    setActiveConversationId(crypto.randomUUID())
    clearChatMessages()
    setChatModify({
      proposalId: proposal.id,
      title: proposal.title,
      agentSlug: slug,
      kind: proposal.kind,
      payload: proposal.payload,
    })
    setSelected(null)
    setChatOpen(true)
    appendChatMessage('agent', presentationText(proposal, agentName), 'neuro')
  }

  const briefing = briefingQuery.data
  const briefingKey = briefing
    ? `${briefing.generatedAt}:${briefing.reportIds.join(',')}:${briefing.proposalIds.join(',')}`
    : null

  useEffect(() => {
    if (!briefing || !briefingKey || seenKeyRef.current === briefingKey) return
    if (briefing.reportIds.length === 0 && briefing.proposalIds.length === 0) return
    seenKeyRef.current = briefingKey
    markSeenMutation.mutate({
      report_ids: briefing.reportIds,
      proposal_ids: briefing.proposalIds,
    })
    // markSeenMutation identity changes per render cycle; the ref guards repeats.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [briefing, briefingKey])

  const briefingMessage = briefing?.message ?? ''
  const hasBriefing =
    briefingMessage.length > 0 && !briefingMessage.startsWith('No new domain recommendations')

  return (
    <PageContainer>
      <PageSection title="Briefing">
        {briefingQuery.isPending ? (
          <p className="text-text-muted mt-3 text-sm" aria-busy="true">
            Loading briefing…
          </p>
        ) : briefingQuery.isError ? (
          <InlineError className="mt-3">
            Could not load the briefing ({briefingQuery.error.message}).
          </InlineError>
        ) : hasBriefing ? (
          <GlassPanel variant="card" padding="md" className="mt-3">
            <p className="text-text text-sm whitespace-pre-line">{briefingMessage}</p>
          </GlassPanel>
        ) : (
          <p className="text-text-muted mt-3 text-sm">
            No new events. Neuro will surface domain recommendations here first.
          </p>
        )}
      </PageSection>

      <hr className="rule-fade my-8" />

      <PageSection title="Pending proposals">
        {proposalsQuery.isPending ? (
          <p className="text-text-muted mt-3 text-sm" aria-busy="true">
            Loading proposals…
          </p>
        ) : proposalsQuery.isError ? (
          <InlineError className="mt-3">
            Could not load proposals ({proposalsQuery.error.message}).
          </InlineError>
        ) : proposalsQuery.data.length === 0 ? (
          <p className="text-text-muted mt-3 text-sm">
            No pending proposals. Domain reviews that suggest a change will appear here.
          </p>
        ) : (
          <div className="button-card-grid mt-3">
            {proposalsQuery.data.map((proposal) => (
              <CardButton key={proposal.id} onClick={() => setSelected(proposal)}>
                <span className="flex items-start justify-between gap-2">
                  <span className="font-heading text-text min-w-0 truncate text-base font-semibold">
                    {proposal.title}
                  </span>
                  <span className="cut-sm bg-secondary text-text shrink-0 px-2 py-0.5 font-mono text-xs">
                    {proposal.domain} · {KIND_LABELS[proposal.kind]}
                  </span>
                </span>
                <span className="text-text-muted mt-1 block font-mono text-xs">
                  {formatDayMonth(proposal.created_at.slice(0, 10))} · {proposal.status}
                </span>
                {proposal.rationale && (
                  <span className="text-text-muted mt-2 line-clamp-3 block text-sm">
                    {proposal.rationale}
                  </span>
                )}
              </CardButton>
            ))}
          </div>
        )}
      </PageSection>

      {selected && (
        <ProposalModal
          proposal={selected}
          onClose={() => setSelected(null)}
          onModify={openModify}
        />
      )}
    </PageContainer>
  )
}
