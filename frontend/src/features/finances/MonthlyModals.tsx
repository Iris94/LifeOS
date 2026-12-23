import { useState } from 'react'
import { ArrowLeftRight, CircleStop } from 'lucide-react'
import { Dot } from '@/components/charts/SliceList'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Tabs } from '@/components/ui/tabs'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import {
  useChangeMonthlyKindMutation,
  useRepeatMutation,
  useSetStatusMutation,
  useStopMonthlyMutation,
} from './api'
import { money, monthLabel, shiftMonth, TYPE_COLOR } from './display'
import type { Cadence, MonthlyKind, Transaction, YearlyItem } from './schemas'
import { InlineError } from '@/components/feedback/InlineError'
import { formatDayMonth } from '@/lib/format'

const KIND_OPTIONS = [
  { value: 'subscription', label: 'Subscription' },
  { value: 'recurring', label: 'Recurring' },
] as const

const CADENCE_OPTIONS = [
  { value: 'monthly', label: 'Every month' },
  { value: 'yearly', label: 'Every year' },
] as const

const KIND_HELP: Record<MonthlyKind, string> = {
  subscription: 'Charged by itself, on about the same date.',
  recurring: 'You pay it yourself. Only the month matters, not the date.',
}

/** The first month a repeated transaction is expected in; months that
 * passed since an old payment are not owed (like the backend). */
function firstDue(transaction: Transaction, cadence: Cadence, currentMonth: string): string {
  const step = cadence === 'yearly' ? 12 : 1
  let due = shiftMonth(transaction.period_month ?? transaction.at.slice(0, 7), step)
  while (due < currentMonth) due = shiftMonth(due, step)
  return due
}

/** Makes a transaction repeat every month or every year. */
export function RepeatModal({
  transaction,
  currentMonth,
  onClose,
}: {
  transaction: Transaction
  currentMonth: string
  onClose: () => void
}) {
  const [cadence, setCadence] = useState<Cadence>('monthly')
  const [kind, setKind] = useState<MonthlyKind>('subscription')
  const repeat = useRepeatMutation()
  const due = monthLabel(firstDue(transaction, cadence, currentMonth))
  return (
    <Modal
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Repeat ${transaction.title}`}
      busyLabel={repeat.isPending ? `Adding to ${cadence}` : undefined}
      footer={
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="button"
            variant="primary"
            onClick={() =>
              repeat.mutate({ id: transaction.id, kind, cadence }, { onSuccess: onClose })
            }
          >
            Add to {cadence}
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-4">
        <Tabs<Cadence>
          options={CADENCE_OPTIONS}
          value={cadence}
          onChange={setCadence}
          ariaLabel="How often it repeats"
          className="mb-0"
        />
        {/* Income arrives by itself, so there is nothing more to ask. */}
        {transaction.type === 'expense' && (
          <>
            <Tabs<MonthlyKind>
              options={KIND_OPTIONS}
              value={kind}
              onChange={setKind}
              ariaLabel="How it is paid"
              className="mb-0"
            />
            <p className="text-text text-sm">{KIND_HELP[kind]}</p>
          </>
        )}
        <p className="text-text-muted text-sm">
          {money(transaction.amount)} appears as expected in {due}, then every{' '}
          {cadence === 'yearly' ? 'year' : 'month'}. The real amount replaces it once it is{' '}
          {transaction.type === 'income' ? 'received' : 'paid'}.
        </p>
        {repeat.error && <InlineError>Could not add it ({repeat.error.message}).</InlineError>}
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

function StopButton({
  title,
  disabled,
  onStop,
}: {
  title: string
  disabled: boolean
  onStop: () => void
}) {
  return (
    <ConfirmButton
      variant="ghost"
      size="icon-sm"
      className="h-9 min-h-9 min-w-9"
      disabled={disabled}
      aria-label={`Stop repeating ${title}`}
      title="Stop repeating"
      confirmLabel="Stop repeating?"
      onConfirm={onStop}
    >
      <CircleStop />
    </ConfirmButton>
  )
}

function RepeatingRow({ row, currentMonth }: { row: Transaction; currentMonth: string }) {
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
            <StopButton title={row.title} disabled={busy} onStop={() => stop.mutate(itemId)} />
          </>
        )}
      </div>
      {error && (
        <InlineError className="pl-5 text-xs">Could not change it ({error.message}).</InlineError>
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
  const shown = rows.filter(
    (row) => row.cadence !== 'yearly' && (row.repeats || row.status === 'expected'),
  )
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
      size="wide"
      description="To add one, find its payment in the table and choose Repeat."
    >
      {/* Columns, not a grid: a short list never leaves a hole under it. */}
      <div className="laptop:columns-2 -mb-4 gap-x-8">
        {groups.map((group) => (
          <section key={group.title} aria-label={group.title} className="break-inside-avoid pb-4">
            <h3 className="section-label">{group.title}</h3>
            {group.rows.length === 0 ? (
              <p className="text-text-muted py-3 text-sm">Nothing repeats here yet.</p>
            ) : (
              <ul>
                {group.rows.map((row) => (
                  <RepeatingRow key={row.id} row={row} currentMonth={currentMonth} />
                ))}
              </ul>
            )}
          </section>
        ))}
      </div>
    </Modal>
  )
}

/** A yearly item outside its month: when it comes and how much it is. */
function UpcomingRow({ item }: { item: YearlyItem }) {
  const stop = useStopMonthlyMutation()
  return (
    <li
      aria-busy={stop.isPending}
      className="border-edge flex flex-wrap items-center gap-x-3 border-b py-2 last:border-b-0"
    >
      <Dot color={TYPE_COLOR[item.type]} expected />
      <div className="min-w-0 flex-1">
        <p className="text-text truncate text-sm font-semibold">{item.title}</p>
        <p className="text-text-muted text-xs">
          {item.kind === 'subscription'
            ? `${formatDayMonth(item.next_due)} ${item.next_due.slice(0, 4)}`
            : monthLabel(item.next_due.slice(0, 7))}
        </p>
      </div>
      <span className="text-gold-text text-sm font-semibold whitespace-nowrap tabular-nums">
        {money(item.amount)}
      </span>
      <StopButton
        title={item.title}
        disabled={stop.isPending}
        onStop={() => stop.mutate(item.id)}
      />
      {stop.error && (
        <InlineError className="w-full text-xs">
          Could not change it ({stop.error.message}).
        </InlineError>
      )}
    </li>
  )
}

/** Everything that repeats once a year: what is due now, then the rest in
 * the order it comes. */
export function YearlyListModal({
  rows,
  items,
  currentMonth,
  onClose,
}: {
  rows: Transaction[]
  items: YearlyItem[]
  currentMonth: string
  onClose: () => void
}) {
  const due = rows.filter(
    (row) => row.cadence === 'yearly' && (row.repeats || row.status === 'expected'),
  )
  const dueItems = new Set(due.map((row) => row.monthly_id))
  const upcoming = items.filter((item) => !dueItems.has(item.id))
  return (
    <Modal
      open
      onOpenChange={(open) => !open && onClose()}
      title="Yearly"
      size="wide"
      description="To add one, find its payment in the table and choose Repeat."
    >
      <div className="laptop:grid-cols-2 grid gap-x-8 gap-y-4">
        <section aria-label="This month">
          <h3 className="section-label">This month</h3>
          {due.length === 0 ? (
            <p className="text-text-muted py-3 text-sm">Nothing yearly is due now.</p>
          ) : (
            <ul>
              {due.map((row) => (
                <RepeatingRow key={row.id} row={row} currentMonth={currentMonth} />
              ))}
            </ul>
          )}
        </section>
        <section aria-label="Coming up">
          <h3 className="section-label">Coming up</h3>
          {upcoming.length === 0 ? (
            <p className="text-text-muted py-3 text-sm">Nothing else repeats every year.</p>
          ) : (
            <ul>
              {upcoming.map((item) => (
                <UpcomingRow key={item.id} item={item} />
              ))}
            </ul>
          )}
        </section>
      </div>
    </Modal>
  )
}
