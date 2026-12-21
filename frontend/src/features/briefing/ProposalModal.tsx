import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { WorkoutProposalDiff } from '@/features/body/WorkoutProposalDiff'
import { FinanceQuestion } from '@/features/finances/FinanceQuestion'
import { initialAnswer } from '@/features/finances/question'
import { formatDayMonth } from '@/lib/format'
import { useAcceptProposalMutation, useRejectProposalMutation } from './api'
import { KIND_LABELS } from './kinds'
import type { AgentProposal } from './schemas'
import { InlineError } from '@/components/feedback/InlineError'

/**
 * Detail view for one pending proposal: rationale, the domain diff
 * (workout compare for body kinds, the answer field for finance
 * questions) and Accept/Reject in the footer.
 * Accepting applies the proposal through the domain's own services;
 * the card in the list behind only opens this.
 */
export function ProposalModal({
  proposal,
  onClose,
  onModify,
}: {
  proposal: AgentProposal
  onClose: () => void
  /** Opens chat with the proposing agent to revise this proposal. */
  onModify?: (proposal: AgentProposal) => void
}) {
  const acceptMutation = useAcceptProposalMutation()
  const rejectMutation = useRejectProposalMutation()
  const isFinance = proposal.kind === 'finance_question'
  // Undefined while a finance question has no usable answer yet.
  const [answer, setAnswer] = useState(() =>
    isFinance ? initialAnswer(proposal.payload) : undefined,
  )
  const busy = acceptMutation.isPending || rejectMutation.isPending
  const error = acceptMutation.error ?? rejectMutation.error

  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      size={isFinance ? 'default' : 'wide'}
      title={proposal.title}
      description={`${proposal.domain} · ${KIND_LABELS[proposal.kind]} · ${formatDayMonth(proposal.created_at.slice(0, 10))}`}
      footer={
        <div className="flex gap-2">
          <Button
            type="button"
            variant="secondary"
            disabled={busy}
            onClick={() => rejectMutation.mutate(proposal.id, { onSuccess: onClose })}
          >
            {isFinance ? 'Do not ask again' : 'Reject'}
          </Button>
          {onModify && proposal.agent_id !== null && (
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              onClick={() => onModify(proposal)}
            >
              Modify with agent
            </Button>
          )}
          <div className="flex-1" />
          <Button
            type="button"
            variant="primary"
            disabled={busy || (isFinance && answer === undefined)}
            onClick={() =>
              acceptMutation.mutate({ id: proposal.id, answer }, { onSuccess: onClose })
            }
          >
            {acceptMutation.isPending ? 'Applying…' : isFinance ? 'Save answer' : 'Accept'}
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-4">
        {proposal.rationale && <p className="text-text text-sm">{proposal.rationale}</p>}
        {isFinance ? (
          <FinanceQuestion payload={proposal.payload} onAnswer={setAnswer} />
        ) : proposal.kind === 'question' ? (
          <p className="rounded-chat border-edge text-text border p-3 text-base">
            {String(proposal.payload.question ?? '')}
          </p>
        ) : proposal.kind === 'playbook_amendment' ? (
          <div className="rounded-chat border-edge text-text border p-3">
            <p className="text-sm">
              Accepting appends this to the {proposal.domain} agent's playbook
              amendments. It takes effect from the next agent run.
            </p>
            <p className="mt-2 text-base whitespace-pre-wrap">
              {String(proposal.payload.amendment ?? '')}
            </p>
          </div>
        ) : proposal.kind === 'goal_extend' ? (
          <div className="rounded-chat border-edge text-text border p-3">
            <p className="text-sm">
              Accepting extends this goal's deadline through the goals service.
            </p>
            <p className="mt-2 text-base">
              {String(proposal.payload.old_target_date ?? '—')} →{' '}
              {String(proposal.payload.new_target_date ?? '—')}
            </p>
          </div>
        ) : proposal.kind === 'goal_create' || proposal.kind === 'schedule_event_create' ? (
          <div className="rounded-chat border-edge text-text border p-3">
            <p className="text-sm">
              Accepting creates this{' '}
              {proposal.kind === 'goal_create' ? 'goal' : 'calendar event'} through the
              owning domain's service.
            </p>
            <p className="mt-2 text-base whitespace-pre-wrap">
              {JSON.stringify(proposal.payload, null, 2)}
            </p>
          </div>
        ) : (
          <WorkoutProposalDiff proposal={proposal} />
        )}
        {error && (
          <InlineError>
            Could not apply this decision ({error.message}).
          </InlineError>
        )}
      </div>
    </Modal>
  )
}
