import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { WorkoutProposalDiff } from '@/features/body/WorkoutProposalDiff'
import { formatDayMonth } from '@/lib/format'
import { useAcceptProposalMutation, useRejectProposalMutation } from './api'
import { KIND_LABELS } from './kinds'
import type { AgentProposal } from './schemas'

/**
 * Detail view for one pending proposal: rationale, the domain diff
 * (workout compare for body kinds) and Accept/Reject in the footer.
 * Accepting applies the proposal through the domain's own services;
 * the card in the list behind only opens this.
 */
export function ProposalModal({
  proposal,
  onClose,
}: {
  proposal: AgentProposal
  onClose: () => void
}) {
  const acceptMutation = useAcceptProposalMutation()
  const rejectMutation = useRejectProposalMutation()
  const busy = acceptMutation.isPending || rejectMutation.isPending
  const error = acceptMutation.error ?? rejectMutation.error

  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      size="wide"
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
            Reject
          </Button>
          <div className="flex-1" />
          <Button
            type="button"
            variant="primary"
            disabled={busy}
            onClick={() => acceptMutation.mutate(proposal.id, { onSuccess: onClose })}
          >
            {acceptMutation.isPending ? 'Applying…' : 'Accept'}
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-4">
        {proposal.rationale && <p className="text-text text-sm">{proposal.rationale}</p>}
        {proposal.kind === 'question' ? (
          <p className="rounded-chat border-edge text-text border p-3 text-base">
            {String(proposal.payload.question ?? '')}
          </p>
        ) : (
          <WorkoutProposalDiff proposal={proposal} />
        )}
        {error && (
          <p role="alert" className="text-gold-text text-sm">
            Could not apply this decision ({error.message}).
          </p>
        )}
      </div>
    </Modal>
  )
}
