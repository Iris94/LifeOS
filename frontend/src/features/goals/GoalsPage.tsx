import { useState } from 'react'
import { Pencil, Target, Trash2 } from 'lucide-react'

import { Dot } from '@/components/charts/SliceList'
import { InlineError } from '@/components/feedback/InlineError'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Skeleton } from '@/components/ui/skeleton'
import { Card } from '@/components/widgets/Card'
import { CardButton } from '@/components/widgets/CardButton'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { DomainFinanceForm } from '@/features/finances/DomainFinanceForm'
import { formatDayMonth, toInputDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useDeleteGoalMutation, useGoalsQuery, useSetGoalStatusMutation } from './api'
import { GoalModal } from './GoalModal'
import type { Goal } from './schemas'

type ModalState = { view: 'add' } | { view: 'edit' | 'extend'; goal: Goal } | null

const STATUS_LABELS: Record<Goal['status'], string> = {
  active: 'Active',
  extended: 'Extended',
  completed: 'Completed',
  failed: 'Failed',
}

function isOpen(goal: Goal): boolean {
  return goal.status === 'active' || goal.status === 'extended'
}

function GoalCard({
  goal,
  onEdit,
  onExtend,
}: {
  goal: Goal
  onEdit: (goal: Goal) => void
  onExtend: (goal: Goal) => void
}) {
  const setStatus = useSetGoalStatusMutation()
  const deleteGoal = useDeleteGoalMutation()
  const today = toInputDate(new Date())
  const overdue = isOpen(goal) && goal.target_date < today
  const dotColor =
    goal.status === 'completed'
      ? 'var(--chart-2)'
      : goal.status === 'failed'
        ? 'var(--gold-text)'
        : goal.status === 'extended'
          ? 'var(--gold)'
          : 'var(--chart-6)'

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
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label={`Edit ${goal.title}`}
            title="Edit"
            onClick={() => onEdit(goal)}
          >
            <Pencil />
          </Button>
          <ConfirmButton
            variant="ghost"
            size="icon-sm"
            className="text-gold-text"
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
        `${formatDayMonth(goal.target_date)}${goal.domain ? ` • ${goal.domain}` : ''}`,
      ]}
    >
      {goal.text && <p className="text-text-muted line-clamp-3 text-sm">{goal.text}</p>}
      {goal.target_amount_bam != null && (
        <p className="text-sm">
          <span className="text-gold-text font-semibold tabular-nums">
            {goal.target_amount_bam.toLocaleString()} KM
          </span>
          {goal.monthly_saving_bam != null && isOpen(goal) && (
            <span className="text-text-muted"> · about {goal.monthly_saving_bam.toLocaleString()} KM/month</span>
          )}
        </p>
      )}
      {overdue && <p className="text-gold-text text-sm font-medium">Deadline passed — extend it or close it.</p>}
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

  const openAdd = () => {
    setModalDirty(false)
    setModalPending(false)
    setModal({ view: 'add' })
  }
  const openEdit = (goal: Goal) => {
    setModalDirty(false)
    setModalPending(false)
    setModal({ view: 'edit', goal })
  }
  const openExtend = (goal: Goal) => {
    setModalDirty(false)
    setModalPending(false)
    setModal({ view: 'extend', goal })
  }

  const goals = goalsQuery.data ?? []

  return (
    <PageContainer grid>
      <div className="button-card-grid col-span-12">
        <CardButton className="items-center justify-center gap-2 text-center" onClick={openAdd}>
          <Target aria-hidden="true" className="text-gold size-8" />
          <span className="text-text text-sm font-semibold">Add goal</span>
          <span className="text-text-muted text-xs">Title, date and why it matters</span>
        </CardButton>
      </div>

      <hr className="rule-fade col-span-12" />

      <PageSection title="Goals" className="col-span-12">
        {goalsQuery.isPending ? (
          <div className="grid grid-cols-1 gap-4 laptop:grid-cols-2 desktop:grid-cols-3" aria-busy="true">
            <Skeleton className="bg-secondary h-44 w-full" />
            <Skeleton className="bg-secondary h-44 w-full" />
            <Skeleton className="bg-secondary h-44 w-full" />
          </div>
        ) : goalsQuery.isError ? (
          <InlineError>Could not load goals ({goalsQuery.error.message}).</InlineError>
        ) : goals.length === 0 ? (
          <p className="text-text-muted text-sm">
            No goals yet. Add one above — or tell Summit in chat what you are aiming for.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-4 laptop:grid-cols-2 desktop:grid-cols-3">
            {goals.map((goal) => (
              <GoalCard key={goal.id} goal={goal} onEdit={openEdit} onExtend={openExtend} />
            ))}
          </div>
        )}
      </PageSection>

      <DomainFinanceForm domain="goals" />

      <Modal
        open={modal !== null}
        onOpenChange={(open) => {
          if (!open) setModal(null)
        }}
        title={
          modal?.view === 'add' ? 'Add goal' : modal?.view === 'extend' ? 'Extend goal' : 'Edit goal'
        }
        dirty={modalDirty}
        busyLabel={modalPending ? 'Saving goal' : undefined}
      >
        {modal && (
          <GoalModal
            key={modal.view === 'add' ? 'new' : modal.goal.id + modal.view}
            goal={modal.view === 'add' ? undefined : modal.goal}
            extend={modal.view === 'extend'}
            onClose={() => setModal(null)}
            onDirtyChange={setModalDirty}
            onPendingChange={setModalPending}
          />
        )}
      </Modal>
    </PageContainer>
  )
}
