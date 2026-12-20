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

  /** Modify: close the detail and open the main chat (Neuro delegates the
   * revision back to the proposing agent server-side). */
  const openModify = (proposal: AgentProposal) => {
    const slug = agentsQuery.data?.find((agent) => agent.id === proposal.agent_id)?.slug ?? 'neuro'
    setChatAgent('neuro')
    setChatModify({ proposalId: proposal.id, title: proposal.title, agentSlug: slug })
    setSelected(null)
    setChatOpen(true)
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
