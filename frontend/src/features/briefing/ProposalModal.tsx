import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Textarea } from '@/components/ui/textarea'
import { WorkoutProposalDiff } from '@/features/body/WorkoutProposalDiff'
import { FinanceQuestion } from '@/features/finances/FinanceQuestion'
import { initialAnswer } from '@/features/finances/question'
import { formatDayMonth } from '@/lib/format'
import { VersionPreview } from '@/features/projects/VersionPreview'
import { useAcceptProposalMutation, useRejectProposalMutation, type ProposalAnswer } from './api'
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
  const isProjectQuestion =
    proposal.kind === 'project_question' || proposal.kind === 'hunt_question'
  const isVersion = proposal.kind === 'project_document'
  const needsAnswer = isFinance || isProjectQuestion
  // Undefined while a question has no usable answer yet.
  const [answer, setAnswer] = useState<ProposalAnswer | undefined>(() =>
    isFinance ? initialAnswer(proposal.payload) : undefined,
  )
  const busy = acceptMutation.isPending || rejectMutation.isPending
  const error = acceptMutation.error ?? rejectMutation.error
  const memoryNotes = (
    Array.isArray(proposal.payload.notes) ? proposal.payload.notes : []
  ).filter(
    (note): note is Record<string, unknown> =>
      typeof note === 'object' && note !== null,
  )

  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      size={needsAnswer || proposal.kind === 'goal_complete' ? 'default' : 'wide'}
      dirty={isProjectQuestion && answer !== undefined}
      busyLabel={isVersion && acceptMutation.isPending ? 'Saving the version' : undefined}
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
            {needsAnswer
              ? 'Do not ask again'
              : proposal.kind === 'goal_complete'
                ? 'Not yet'
                : 'Reject'}
          </Button>
          {onModify &&
            proposal.agent_id !== null &&
            proposal.kind !== 'goal_complete' &&
            !isProjectQuestion && (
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
            disabled={busy || (needsAnswer && answer === undefined)}
            onClick={() =>
              acceptMutation.mutate({ id: proposal.id, answer }, { onSuccess: onClose })
            }
          >
            {acceptMutation.isPending
              ? 'Applying…'
              : needsAnswer
                ? 'Save answer'
                : isVersion
                  ? 'Accept the version'
                  : 'Accept'}
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-4">
        {proposal.rationale && !isVersion && (
          <p className="text-text text-sm">{proposal.rationale}</p>
        )}
        {isFinance ? (
          <FinanceQuestion payload={proposal.payload} onAnswer={setAnswer} />
        ) : isVersion ? (
          <VersionPreview documentId={String(proposal.payload.document_id)} />
        ) : isProjectQuestion ? (
          <label className="field-label">
            {String(proposal.payload.question ?? '')}
            <Textarea
              className="min-h-32"
              maxLength={4000}
              onChange={(event) =>
                setAnswer(event.target.value.trim() ? { text: event.target.value } : undefined)
              }
            />
            <span className="text-text-muted text-xs font-normal">
              Your answer is added to the project's description.
            </span>
          </label>
        ) : proposal.kind === 'goal_complete' ? null : proposal.kind === 'hunt_outreach' ? (
          <div className="rounded-chat border-edge text-text border p-3">
            <p className="text-sm">
              To:{' '}
              {[
                String(proposal.payload.recipient_name ?? ''),
                String(proposal.payload.recipient_email ?? ''),
              ]
                .filter(Boolean)
                .join(' · ') || '—'}
              {String(proposal.payload.subject ?? '') && (
                <>
                  <br />
                  Subject: {String(proposal.payload.subject)}
                </>
              )}
            </p>
            <p className="mt-2 text-base whitespace-pre-wrap">
              {String(proposal.payload.draft ?? '')}
            </p>
            <p className="text-text-muted mt-2 text-xs">
              Accepting saves this draft as decided. Nothing is sent by Life OS.
            </p>
          </div>
        ) : proposal.kind === 'question' ? (
          <p className="rounded-chat border-edge text-text border p-3 text-base">
            {String(proposal.payload.question ?? '')}
          </p>
        ) : proposal.kind === 'playbook_amendment' ? (
          <div className="rounded-chat border-edge text-text border p-3">
            <p className="text-sm">
              Accepting appends this to the {proposal.domain} agent's playbook amendments. It takes
              effect from the next agent run.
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
        ) : proposal.kind === 'memory_import' ? (
          <div className="rounded-chat border-edge text-text border p-3">
            <p className="text-sm">
              Accepting saves these notes to Neuro's memory; notes tagged with a domain also
              land in that agent's inbox.
            </p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
              {memoryNotes.map((note, index) => (
                <li key={index}>
                  <span className="font-medium">{String(note.content ?? '')}</span>
                  <span className="text-text-muted text-xs">
                    {' '}
                    — {String(note.kind ?? '')}
                    {note.domain ? ` · ${String(note.domain)}` : ''}
                    {note.expires_at ? ` · until ${String(note.expires_at)}` : ''}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ) : proposal.kind === 'goal_create' || proposal.kind === 'schedule_event_create' ? (
          <div className="rounded-chat border-edge text-text border p-3">
            <p className="text-sm">
              Accepting creates this {proposal.kind === 'goal_create' ? 'goal' : 'calendar event'}{' '}
              through the owning domain's service.
            </p>
            <p className="mt-2 text-base whitespace-pre-wrap">
              {JSON.stringify(proposal.payload, null, 2)}
            </p>
          </div>
        ) : (
          <WorkoutProposalDiff proposal={proposal} />
        )}
        {error && <InlineError>Could not apply this decision ({error.message}).</InlineError>}
      </div>
    </Modal>
  )
}
