import { useState } from 'react'
import { Trash2 } from 'lucide-react'

import { Dot } from '@/components/charts/SliceList'
import { InlineError } from '@/components/feedback/InlineError'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Skeleton } from '@/components/ui/skeleton'
import { Card } from '@/components/widgets/Card'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { DomainFinanceSummary } from '@/features/finances/DomainFinanceSummary'
import { formatDayMonth, toInputDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useDeleteGoalMutation, useGoalsQuery, useSetGoalStatusMutation } from './api'
import { GoalModal } from './GoalModal'
import type { Goal } from './schemas'

// Goals are created in chat (Neuro delegates capture to Summit); this
// page only reviews them and runs status actions. The only form left
// is Extend (a new-date status change).
type ModalState = { goal: Goal } | null

const STATUS_LABELS: Record<Goal['status'], string> = {
  active: 'Active',
  extended: 'Extended',
  completed: 'Completed',
  failed: 'Failed',
}

function isOpen(goal: Goal): boolean {
  return goal.status === 'active' || goal.status === 'extended'
}

function GoalCard({ goal, onExtend }: { goal: Goal; onExtend: (goal: Goal) => void }) {
  const setStatus = useSetGoalStatusMutation()
  const deleteGoal = useDeleteGoalMutation()
  const today = toInputDate(new Date())
  const overdue = isOpen(goal) && goal.target_date !== null && goal.target_date < today
  const dotColor =
    goal.status === 'completed'
      ? 'var(--flow-income)'
      : goal.status === 'failed'
        ? 'var(--gold-text)'
        : goal.status === 'extended'
          ? 'var(--gold)'
          : 'var(--data-2)'

  return (
    <Card
      title={goal.title}
      badge={
        <span className="flex shrink-0 items-center gap-2">
          <span
            className={cn(
              'cut-sm inline-flex items-center gap-1.5 px-2 py-0.5 font-mono text-[11px] whitespace-nowrap',
              goal.status === 'extended' ? 'bg-gold text-on-gold' : 'bg-secondary text-text',
            )}
          >
            <Dot color={dotColor} />
            {STATUS_LABELS[goal.status]}
          </span>
          <ConfirmButton
            variant="ghost"
            size="icon-sm"
            className="action-delete"
            aria-label={`Delete ${goal.title}`}
            confirmLabel="Delete this goal?"
            disabled={deleteGoal.isPending}
            onConfirm={() => deleteGoal.mutate(goal.id)}
          >
            <Trash2 />
          </ConfirmButton>
        </span>
      }
      lines={[
        `${goal.target_date ? formatDayMonth(goal.target_date) : 'No deadline'}${goal.domain ? ` • ${goal.domain}` : ''}${goal.extra_domains.length > 0 ? ` • also ${goal.extra_domains.join(', ')}` : ''}`,
      ]}
    >
      {goal.text && <p className="text-text-muted line-clamp-3 text-sm">{goal.text}</p>}
      {goal.target_amount_bam != null && (
        <p className="text-sm">
          <span className="text-gold-text font-semibold tabular-nums">
            {goal.target_amount_bam.toLocaleString()} KM
          </span>
          {goal.monthly_saving_bam != null && isOpen(goal) && (
            <span className="text-text-muted">
              {' '}
              · about {goal.monthly_saving_bam.toLocaleString()} KM/month
            </span>
          )}
          {goal.saved_this_month_bam != null && goal.saved_this_month_bam > 0 && isOpen(goal) && (
            <span className="text-text-muted">
              {' · '}
              {goal.saved_this_month_bam.toLocaleString()} KM set aside this month
            </span>
          )}
        </p>
      )}
      {overdue && (
        <p className="text-gold-text text-sm font-medium">
          Deadline passed — extend it or close it.
        </p>
      )}
      {goal.finance_note && isOpen(goal) && (
        <p className="text-text-muted text-xs">{goal.finance_note}</p>
      )}
      {setStatus.isError && (
        <InlineError>Could not update the goal ({setStatus.error.message}).</InlineError>
      )}
      <div className="mt-auto flex flex-wrap gap-2 pt-1">
        {isOpen(goal) ? (
          <>
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={setStatus.isPending}
              onClick={() => setStatus.mutate({ id: goal.id, status: 'completed' })}
            >
              Mark completed
            </Button>
            <Button type="button" variant="secondary" size="sm" onClick={() => onExtend(goal)}>
              Extend
            </Button>
            <ConfirmButton
              variant="ghost"
              size="sm"
              className="text-gold-text"
              confirmLabel="Mark this goal as failed?"
              disabled={setStatus.isPending}
              onConfirm={() => setStatus.mutate({ id: goal.id, status: 'failed' })}
            >
              Failed
            </ConfirmButton>
          </>
        ) : (
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={setStatus.isPending}
            onClick={() => setStatus.mutate({ id: goal.id, status: 'active' })}
          >
            Reopen
          </Button>
        )}
      </div>
    </Card>
  )
}

export function GoalsPage() {
  const goalsQuery = useGoalsQuery()
  const [modal, setModal] = useState<ModalState>(null)
  const [modalDirty, setModalDirty] = useState(false)
  const [modalPending, setModalPending] = useState(false)
  const [modalValid, setModalValid] = useState(false)

  const openExtend = (goal: Goal) => {
    setModalDirty(false)
    setModalPending(false)
    setModalValid(false)
    setModal({ goal })
  }

  const goals = goalsQuery.data ?? []
  const openGoals = goals.filter(isOpen)
  const finishedGoals = goals.filter((goal) => !isOpen(goal))
  const gridClassName = 'laptop:grid-cols-2 desktop:grid-cols-3 grid grid-cols-1 gap-4'

  return (
    <PageContainer grid>
      <PageSection title="Goals" className="col-span-12">
        {goalsQuery.isPending ? (
          <div className={gridClassName} aria-busy="true">
            <Skeleton className="bg-secondary h-44 w-full" />
            <Skeleton className="bg-secondary h-44 w-full" />
            <Skeleton className="bg-secondary h-44 w-full" />
          </div>
        ) : goalsQuery.isError ? (
          <InlineError>Could not load goals ({goalsQuery.error.message}).</InlineError>
        ) : goals.length === 0 ? (
          <p className="text-text-muted text-sm">
            No goals yet. Tell Neuro in chat what you are aiming for.
          </p>
        ) : openGoals.length === 0 ? (
          <p className="text-text-muted text-sm">
            No active goals — finished ones are kept below.
          </p>
        ) : (
          <div className={gridClassName}>
            {openGoals.map((goal) => (
              <GoalCard key={goal.id} goal={goal} onExtend={openExtend} />
            ))}
          </div>
        )}
      </PageSection>

      {finishedGoals.length > 0 && (
        <PageSection title="Finished" className="col-span-12">
          <div className={gridClassName}>
            {finishedGoals.map((goal) => (
              <GoalCard key={goal.id} goal={goal} onExtend={openExtend} />
            ))}
          </div>
        </PageSection>
      )}

      <DomainFinanceSummary domain="goals" />

      <Modal
        open={modal !== null}
        onOpenChange={(open) => {
          if (!open) setModal(null)
        }}
        title="Extend goal"
        dirty={modalDirty}
        busyLabel={modalPending ? 'Saving goal' : undefined}
        footer={
          modal && (
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setModal(null)}>
                Cancel
              </Button>
              <Button type="submit" form="goal-form" variant="primary" disabled={!modalValid}>
                Extend goal
              </Button>
            </div>
          )
        }
      >
        {modal && (
          <GoalModal
            key={modal.goal.id}
            goal={modal.goal}
            extend
            onClose={() => setModal(null)}
            onDirtyChange={setModalDirty}
            onPendingChange={setModalPending}
            onValidityChange={setModalValid}
          />
        )}
      </Modal>
    </PageContainer>
  )
}
