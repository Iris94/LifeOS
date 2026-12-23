import { useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router'

import { InlineError } from '@/components/feedback/InlineError'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { useAcceptProposalMutation, useRejectProposalMutation } from '@/features/briefing/api'
import type { AgentProposal } from '@/features/briefing/schemas'
import { useCreateEntryMutation, useUpdateVehicleMutation } from '@/features/car/api'
import type { Vehicle } from '@/features/car/schemas'
import { useSetStatusMutation } from '@/features/finances/api'
import { initialAnswer, questionSchema, type FinanceAnswer } from '@/features/finances/question'
import type { Transaction } from '@/features/finances/schemas'
import { useSetGoalStatusMutation } from '@/features/goals/api'
import type { Goal } from '@/features/goals/schemas'
import { useUpdateProjectMutation } from '@/features/projects/api'
import type { Project } from '@/features/projects/schemas'
import { useCompleteNoteMutation, useDeleteNoteMutation } from '@/features/schedule/api'
import type { ScheduleNote } from '@/features/schedule/schemas'
import { toInputDate } from '@/lib/format'

/* The buttons of an Overview row. Every row has the same three places in the
 * same order: solve it, change it, dismiss it. A place with nothing to offer
 * stays empty, so the columns always line up. Every action goes through the
 * domain's own mutation. */

type MainVariant = 'primary' | 'secondary'

interface Slot {
  label: string
  onClick: () => void
}

interface SlotsProps {
  /** Gold only in the first row, the one to solve first. */
  main: MainVariant
  solve: Slot
  /** A route instead of an action opens the item's own page. */
  change?: Slot | { label: string; to: string }
  /** Always asked twice: it closes the item without solving it. */
  dismiss?: Slot
  pending?: boolean
  error?: Error | null
}

const GRID = 'grid grid-cols-3 gap-2'
const SLOT = 'w-full min-w-0 px-1.5 text-[13px]'

function SlotLabel({ children }: { children: ReactNode }) {
  return <span className="truncate">{children}</span>
}

function Slots({ main, solve, change, dismiss, pending = false, error }: SlotsProps) {
  return (
    <>
      <div className={GRID}>
        <Button
          type="button"
          variant={main}
          size="sm"
          className={SLOT}
          title={solve.label}
          disabled={pending}
          onClick={solve.onClick}
        >
          <SlotLabel>{solve.label}</SlotLabel>
        </Button>
        {!change ? (
          <span />
        ) : 'to' in change ? (
          <Button asChild variant="chip" size="sm" className={SLOT}>
            <Link to={change.to}>{change.label}</Link>
          </Button>
        ) : (
          <Button
            type="button"
            variant="chip"
            size="sm"
            className={SLOT}
            disabled={pending}
            onClick={change.onClick}
          >
            <SlotLabel>{change.label}</SlotLabel>
          </Button>
        )}
        {dismiss ? (
          <ConfirmButton
            variant="ghost"
            size="sm"
            className={SLOT}
            confirmLabel="Sure?"
            disabled={pending}
            onConfirm={dismiss.onClick}
          >
            <SlotLabel>{dismiss.label}</SlotLabel>
          </ConfirmButton>
        ) : (
          <span />
        )}
      </div>
      {error && (
        <InlineError className="mt-2">Could not save this ({error.message}).</InlineError>
      )}
    </>
  )
}

/** One field answered in place, on the same three columns. */
function InlineField({
  label,
  type,
  min,
  initial = '',
  pending,
  error,
  onSave,
  onCancel,
}: {
  label: string
  type: 'date' | 'number'
  min: string | number
  initial?: string
  pending: boolean
  error: Error | null
  onSave: (value: string) => void
  onCancel: () => void
}) {
  const [value, setValue] = useState(initial)
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (value && !pending) onSave(value)
  }
  return (
    <form onSubmit={submit} className={GRID}>
      <label className="field-label col-span-3">
        {label}
        <Input
          type={type}
          min={min}
          required
          autoFocus
          value={value}
          onChange={(event) => setValue(event.target.value)}
        />
      </label>
      <Button
        type="submit"
        variant="primary"
        size="sm"
        className={SLOT}
        disabled={!value || pending}
      >
        {pending ? 'Saving' : 'Save'}
      </Button>
      <Button
        type="button"
        variant="chip"
        size="sm"
        className={SLOT}
        disabled={pending}
        onClick={onCancel}
      >
        Cancel
      </Button>
      {error && (
        <InlineError className="col-span-3">Could not save this ({error.message}).</InlineError>
      )}
    </form>
  )
}

function tomorrow(): string {
  const date = new Date()
  date.setDate(date.getDate() + 1)
  return toInputDate(date)
}

export function MoneyActions({ row, main }: { row: Transaction; main: MainVariant }) {
  const setStatus = useSetStatusMutation()
  const isIncome = row.type === 'income'
  return (
    <Slots
      main={main}
      solve={{
        label: isIncome ? 'It arrived' : 'I paid it',
        onClick: () => setStatus.mutate({ id: row.id, status: 'completed' }),
      }}
      change={{ label: 'Open', to: '/finances' }}
      dismiss={{
        label: isIncome ? 'Not coming' : 'Skip',
        onClick: () => setStatus.mutate({ id: row.id, status: 'skipped' }),
      }}
      pending={setStatus.isPending}
      error={setStatus.error}
    />
  )
}

export function ProposalActions({
  proposal,
  main,
  onOpen,
  onModify,
}: {
  proposal: AgentProposal
  main: MainVariant
  onOpen: () => void
  onModify: () => void
}) {
  const accept = useAcceptProposalMutation()
  const reject = useRejectProposalMutation()
  const shared = {
    main,
    pending: accept.isPending || reject.isPending,
    error: accept.error ?? reject.error,
  }
  const answer = (given: FinanceAnswer) => () => accept.mutate({ id: proposal.id, answer: given })
  const dontAsk = { label: "Don't ask", onClick: () => reject.mutate(proposal.id) }

  if (proposal.kind === 'project_question') {
    return <Slots {...shared} solve={{ label: 'Answer', onClick: onOpen }} dismiss={dontAsk} />
  }
  if (proposal.kind === 'goal_complete') {
    return (
      <Slots
        {...shared}
        solve={{ label: 'Yes, done', onClick: () => accept.mutate({ id: proposal.id }) }}
        dismiss={{ label: 'Not yet', onClick: () => reject.mutate(proposal.id) }}
      />
    )
  }

  const question =
    proposal.kind === 'finance_question'
      ? questionSchema.safeParse(proposal.payload).data
      : undefined
  switch (question?.topic) {
    case 'overdue': {
      const isIncome = question.type === 'income'
      return (
        <Slots
          {...shared}
          solve={{
            label: isIncome ? 'It arrived' : 'I paid it',
            onClick: answer({ choice: 'paid' }),
          }}
          change={{
            label: isIncome ? 'Still waiting' : 'I still owe it',
            onClick: answer({ choice: 'owed' }),
          }}
          dismiss={{
            label: isIncome ? 'Not coming' : 'Skip',
            onClick: answer({ choice: 'skipped' }),
          }}
        />
      )
    }
    case 'goal_spend':
      return (
        <Slots
          {...shared}
          solve={{ label: 'Yes, done', onClick: answer({ choice: 'completed' }) }}
          change={{ label: 'Not yet', onClick: answer({ choice: 'not_yet' }) }}
          dismiss={dontAsk}
        />
      )
    case 'category': {
      const given = initialAnswer(proposal.payload)
      const category = given && 'category' in given ? given.category : question.suggestion
      return (
        <Slots
          {...shared}
          solve={{ label: category, onClick: answer({ category }) }}
          change={{ label: 'Other', onClick: onOpen }}
          dismiss={dontAsk}
        />
      )
    }
    case 'savings':
      return (
        <Slots
          {...shared}
          solve={{ label: 'Yes', onClick: answer({ amount: question.amount }) }}
          change={{ label: 'Correct it', onClick: onOpen }}
          dismiss={dontAsk}
        />
      )
    default:
      // The user must see what they accept, so accepting lives behind Review.
      return (
        <Slots
          {...shared}
          solve={{ label: 'Review', onClick: onOpen }}
          change={
            proposal.agent_id !== null ? { label: 'Modify', onClick: onModify } : undefined
          }
          dismiss={{ label: 'Reject', onClick: () => reject.mutate(proposal.id) }}
        />
      )
  }
}

export function GoalActions({
  goal,
  extension,
  main,
}: {
  goal: Goal
  extension: AgentProposal | null
  main: MainVariant
}) {
  const setStatus = useSetGoalStatusMutation()
  const accept = useAcceptProposalMutation()
  const reject = useRejectProposalMutation()
  const [moving, setMoving] = useState(false)
  const pending = setStatus.isPending || accept.isPending || reject.isPending
  const error = setStatus.error ?? accept.error ?? reject.error
  const offeredDate = extension ? String(extension.payload.new_target_date ?? '') : ''

  /** Closing or moving the goal by hand also settles the agent's offer. */
  const change = (status: 'completed' | 'failed' | 'extended', targetDate?: string) =>
    setStatus.mutate(
      { id: goal.id, status, ...(targetDate ? { target_date: targetDate } : {}) },
      {
        onSuccess: () => {
          setMoving(false)
          if (extension) reject.mutate(extension.id)
        },
      },
    )

  if (moving) {
    return (
      <InlineField
        label="New target date"
        type="date"
        min={tomorrow()}
        initial={offeredDate}
        pending={pending}
        error={error}
        onSave={(value) => {
          if (extension && value === offeredDate) {
            accept.mutate({ id: extension.id }, { onSuccess: () => setMoving(false) })
          } else {
            change('extended', value)
          }
        }}
        onCancel={() => setMoving(false)}
      />
    )
  }
  return (
    <Slots
      main={main}
      solve={{ label: 'Completed', onClick: () => change('completed') }}
      change={{ label: 'Move', onClick: () => setMoving(true) }}
      dismiss={{ label: 'Failed', onClick: () => change('failed') }}
      pending={pending}
      error={error}
    />
  )
}

export function ProjectActions({ project, main }: { project: Project; main: MainVariant }) {
  const update = useUpdateProjectMutation()
  const [moving, setMoving] = useState(false)
  if (moving) {
    return (
      <InlineField
        label="New target date"
        type="date"
        min={tomorrow()}
        pending={update.isPending}
        error={update.error}
        onSave={(target_date) =>
          update.mutate(
            { id: project.id, body: { target_date } },
            { onSuccess: () => setMoving(false) },
          )
        }
        onCancel={() => setMoving(false)}
      />
    )
  }
  return (
    <Slots
      main={main}
      solve={{
        label: 'Finished',
        onClick: () => update.mutate({ id: project.id, body: { status: 'done' } }),
      }}
      change={{ label: 'Move', onClick: () => setMoving(true) }}
      dismiss={{
        label: 'Pause',
        onClick: () => update.mutate({ id: project.id, body: { status: 'paused' } }),
      }}
      pending={update.isPending}
      error={update.error}
    />
  )
}

export function RegistrationActions({ vehicle, main }: { vehicle: Vehicle; main: MainVariant }) {
  const update = useUpdateVehicleMutation()
  const [editing, setEditing] = useState(false)
  if (editing) {
    return (
      <InlineField
        label="Registered until"
        type="date"
        min={tomorrow()}
        pending={update.isPending}
        error={update.error}
        onSave={(value) =>
          update.mutate(
            { id: vehicle.id, body: { registration_expires: value } },
            { onSuccess: () => setEditing(false) },
          )
        }
        onCancel={() => setEditing(false)}
      />
    )
  }
  return (
    <Slots
      main={main}
      solve={{ label: 'Renewed', onClick: () => setEditing(true) }}
      change={{ label: 'Open', to: '/car' }}
    />
  )
}

export function ServiceActions({
  vehicle,
  currentKm,
  main,
}: {
  vehicle: Vehicle
  currentKm: number
  main: MainVariant
}) {
  const createEntry = useCreateEntryMutation()
  const update = useUpdateVehicleMutation()
  const [editing, setEditing] = useState(false)
  // A retry after a failed second step must not log the service twice.
  const isLogged = useRef(false)

  const save = async (value: string) => {
    try {
      if (!isLogged.current) {
        await createEntry.mutateAsync({
          vehicleId: vehicle.id,
          kind: 'service',
          mileage_km: currentKm,
          text: 'Small service',
          occurred_on: toInputDate(new Date()),
        })
        isLogged.current = true
      }
      await update.mutateAsync({ id: vehicle.id, body: { next_service_km: Number(value) } })
      isLogged.current = false
      setEditing(false)
    } catch {
      // The mutation error renders under the field; the typed value stays.
    }
  }

  if (editing) {
    return (
      <InlineField
        label="Next service at (km)"
        type="number"
        min={currentKm + 1}
        pending={createEntry.isPending || update.isPending}
        error={createEntry.error ?? update.error}
        onSave={(value) => void save(value)}
        onCancel={() => setEditing(false)}
      />
    )
  }
  return (
    <Slots
      main={main}
      solve={{ label: 'Done', onClick: () => setEditing(true) }}
      change={{ label: 'Open', to: '/car' }}
    />
  )
}

export function NoteActions({ note, main }: { note: ScheduleNote; main: MainVariant }) {
  const complete = useCompleteNoteMutation()
  const remove = useDeleteNoteMutation()
  return (
    <Slots
      main={main}
      solve={{ label: 'Done', onClick: () => complete.mutate(note.id) }}
      change={{ label: 'Open', to: '/schedule' }}
      dismiss={{ label: 'Delete', onClick: () => remove.mutate(note.id) }}
      pending={complete.isPending || remove.isPending}
      error={complete.error ?? remove.error}
    />
  )
}
