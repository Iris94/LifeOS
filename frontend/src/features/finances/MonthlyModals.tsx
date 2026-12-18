import { useState } from 'react'
import { ArrowLeftRight, CircleStop } from 'lucide-react'
import { Dot } from '@/components/charts/SliceList'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Tabs } from '@/components/ui/tabs'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import {
  useChangeMonthlyKindMutation,
  useRepeatMonthlyMutation,
  useSetStatusMutation,
  useStopMonthlyMutation,
} from './api'
import { money, monthLabel, TYPE_COLOR } from './display'
import type { MonthlyKind, Transaction } from './schemas'
import { InlineError } from '@/components/feedback/InlineError'

const KIND_OPTIONS = [
  { value: 'subscription', label: 'Subscription' },
  { value: 'recurring', label: 'Recurring' },
] as const

const KIND_HELP: Record<MonthlyKind, string> = {
  subscription: 'Charged by itself, on about the same date every month.',
  recurring: 'You pay it yourself. Only the month matters, not the date.',
}

/** Turns a transaction into a monthly item. */
export function MakeMonthlyModal({
  transaction,
  currentMonth,
  onClose,
}: {
  transaction: Transaction
  currentMonth: string
  onClose: () => void
}) {
  const [kind, setKind] = useState<MonthlyKind>('subscription')
  const repeat = useRepeatMonthlyMutation()
  const isOld = transaction.at.slice(0, 7) < currentMonth
  return (
    <Modal
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Repeat ${transaction.title} every month`}
      busyLabel={repeat.isPending ? 'Adding to monthly' : undefined}
      footer={
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="button"
            variant="primary"
            onClick={() => repeat.mutate({ id: transaction.id, kind }, { onSuccess: onClose })}
          >
            Add to monthly
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-4">
        <Tabs<MonthlyKind>
          options={KIND_OPTIONS}
          value={kind}
          onChange={setKind}
          ariaLabel="How it repeats"
          className="mb-0"
        />
        <p className="text-text text-sm">{KIND_HELP[kind]}</p>
        <p className="text-text-muted text-sm">
          {isOld ? 'Starting with this month' : 'From next month'}, {money(transaction.amount)}{' '}
          appears as expected on the 1st. The real amount replaces it once it is paid.
        </p>
        {repeat.error && (
          <InlineError>
            Could not add it ({repeat.error.message}).
          </InlineError>
        )}
      </div>
    </Modal>
  )
}

function statusText(row: Transaction, currentMonth: string): string {
  const older = row.period_month && row.period_month < currentMonth ? row.period_month : null
  const month = older ? monthLabel(older) : 'this month'
  if (row.status === 'skipped') return `Skipped ${month}`
  if (row.status === 'completed') {
    return `${row.type === 'income' ? 'Received' : 'Paid'}${older ? ` for ${month}` : ''}`
  }
  if (older) return `Still open from ${month}`
  if (row.kind === 'subscription') return `Around day ${Number(row.at.slice(8, 10))}`
  return row.type === 'income' ? 'Waiting to arrive' : 'To pay'
}

function MonthlyRow({ row, currentMonth }: { row: Transaction; currentMonth: string }) {
  const setStatus = useSetStatusMutation()
  const changeKind = useChangeMonthlyKindMutation()
  const stop = useStopMonthlyMutation()
  const busy = setStatus.isPending || changeKind.isPending || stop.isPending
  const error = setStatus.error ?? changeKind.error ?? stop.error
  const otherKind = row.kind === 'subscription' ? 'recurring' : 'subscription'
  const itemId = row.monthly_id

  return (
    <li aria-busy={busy} className="border-edge border-b py-2 last:border-b-0">
      <div className="flex items-center gap-3">
        <Dot color={TYPE_COLOR[row.type]} expected={row.status !== 'completed'} />
        <span className="text-text min-w-0 flex-1 truncate text-sm font-semibold">{row.title}</span>
        <span className="text-gold-text text-sm font-semibold whitespace-nowrap tabular-nums">
          {money(row.amount)}
        </span>
      </div>
      <div className="flex min-h-9 flex-wrap items-center gap-1 pl-5.5">
        <p className="text-text-muted flex-1 text-xs">{statusText(row, currentMonth)}</p>
        {row.status !== 'expected' && row.source === 'system' && (
          // Rows the user typed in are corrected in the table instead.
          <Button
            type="button"
            variant="ghost"
            size="chip"
            className="px-2.5"
            disabled={busy}
            aria-label={`Undo ${row.title}`}
            onClick={() => setStatus.mutate({ id: row.id, status: 'expected' })}
          >
            Undo
          </Button>
        )}
        {row.status === 'expected' && (
          <>
            <Button
              type="button"
              variant="primary"
              size="chip"
              disabled={busy}
              onClick={() => setStatus.mutate({ id: row.id, status: 'completed' })}
            >
              {row.type === 'income' ? 'Mark received' : 'Mark paid'}
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="chip"
              disabled={busy}
              onClick={() => setStatus.mutate({ id: row.id, status: 'skipped' })}
            >
              Skip
            </Button>
          </>
        )}
        {row.repeats && itemId && (
          <>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              className="size-9 min-h-9"
              disabled={busy}
              aria-label={`Make ${row.title} ${otherKind}`}
              title={`Make ${otherKind}`}
              onClick={() => changeKind.mutate({ itemId, kind: otherKind })}
            >
              <ArrowLeftRight />
            </Button>
            <ConfirmButton
              variant="ghost"
              size="icon-sm"
              className="h-9 min-h-9 min-w-9"
              disabled={busy}
              aria-label={`Stop repeating ${row.title}`}
              title="Stop repeating"
              confirmLabel="Stop repeating?"
              onConfirm={() => stop.mutate(itemId)}
            >
              <CircleStop />
            </ConfirmButton>
          </>
        )}
      </div>
      {error && (
        <InlineError className="pl-5 text-xs">
          Could not change it ({error.message}).
        </InlineError>
      )}
    </li>
  )
}

/** Everything that repeats this month, with its state. Items are added
 * from the table only. */
export function MonthlyListModal({
  rows,
  currentMonth,
  onClose,
}: {
  rows: Transaction[]
  currentMonth: string
  onClose: () => void
}) {
  const shown = rows.filter((row) => row.repeats || row.status === 'expected')
  const expenses = shown.filter((row) => row.type === 'expense')
  const groups = [
    { title: 'Subscriptions', rows: expenses.filter((row) => row.kind === 'subscription') },
    { title: 'Recurring', rows: expenses.filter((row) => row.kind === 'recurring') },
    { title: 'Planned', rows: shown.filter((row) => row.kind === 'planned') },
    { title: 'Income', rows: shown.filter((row) => row.type === 'income') },
  ]
  return (
    <Modal
      open
      onOpenChange={(open) => !open && onClose()}
      title="Monthly"
      description="To add one, find its payment in the table and choose Repeat monthly."
    >
      {/* Columns, not a grid: a short list never leaves a hole under it. */}
      <div className="-mb-4 gap-x-8 laptop:columns-2">
        {groups.map((group) => (
          <section
            key={group.title}
            aria-label={group.title}
            className="break-inside-avoid pb-4"
          >
            <h3 className="section-label">{group.title}</h3>
            {group.rows.length === 0 ? (
              <p className="text-text-muted py-3 text-sm">Nothing repeats here yet.</p>
            ) : (
              <ul>
                {group.rows.map((row) => (
                  <MonthlyRow key={row.id} row={row} currentMonth={currentMonth} />
                ))}
              </ul>
            )}
          </section>
        ))}
      </div>
    </Modal>
  )
}
