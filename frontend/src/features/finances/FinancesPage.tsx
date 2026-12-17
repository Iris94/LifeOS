import { lazy, Suspense, useMemo, useState, type FormEvent } from 'react'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { createDataTableColumnHelper, DataTable } from '@/components/data/DataTable'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { SegmentedPill } from '@/components/ui/segmented-pill'
import { Skeleton } from '@/components/ui/skeleton'
import { AddCardButton } from '@/components/widgets/AddCardButton'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { NUMERIC_CELL_STYLE } from '@/features/body/workoutAppearance'
import { useMediaQuery } from '@/hooks/useMediaQuery'
import { formatDayMonth, toInputDate } from '@/lib/format'
import {
  useCategoriesQuery,
  useCreateCategoryMutation,
  useCreateTransactionMutation,
  useDayStatsQuery,
  useDeleteTransactionMutation,
  useGroupStatsQuery,
  useRunFinanceJobMutation,
  useFinanceSummaryQuery,
  useTransactionsInfiniteQuery,
  useTransactionsQuery,
  useUpdateTransactionMutation,
} from './api'
import { TRANSACTION_TYPES, TRANSACTION_TYPE_BY_VALUE, transactionTypeStyle } from './constants'
import type { FinanceTransaction, TransactionType } from './schemas'

const ExpenseTrendChart = lazy(() =>
  import('./FinancesCharts').then((m) => ({ default: m.ExpenseTrendChart })),
)
const GroupBarsChart = lazy(() =>
  import('./FinancesCharts').then((m) => ({ default: m.GroupBarsChart })),
)

const DESKTOP_PAGE_SIZE = 25
const MOBILE_PAGE_SIZE = 10
const PERIOD_OPTIONS = [
  { value: '7', label: '7d' },
  { value: '30', label: '30d' },
  { value: '90', label: '90d' },
]
const GROUP_OPTIONS = ['essential', 'subscriptions', 'lifestyle', 'cash', 'income', 'other']

function addDays(date: Date, days: number): Date {
  const next = new Date(date)
  next.setDate(next.getDate() + days)
  return next
}

function toLocalInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${toInputDate(date)}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function money(value: number): string {
  return `${value.toFixed(2)} BAM`
}

const txHelper = createDataTableColumnHelper<FinanceTransaction>()
const txColumns = [
  txHelper.accessor((row) => row.occurred_at, {
    id: 'date',
    header: 'Date',
    sortFn: 'datetime',
    cell: (info) => {
      const date = new Date(info.getValue<string>())
      return `${formatDayMonth(info.getValue<string>().slice(0, 10))} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
    },
    meta: { mobile: 'subtitle' },
  }),
  txHelper.accessor('merchant', {
    header: 'Merchant',
    sortFn: 'alphanumeric',
    meta: { mobile: 'title' },
  }),
  txHelper.accessor((row) => row.category_name ?? 'Uncategorized', {
    id: 'category',
    header: 'Category',
    sortFn: 'alphanumeric',
    cell: (info) => (
      <span className="cut-sm bg-secondary text-text px-2 py-0.5 text-xs whitespace-nowrap">
        {info.getValue<string>()}
      </span>
    ),
    meta: { mobile: 'subtitle' },
  }),
  txHelper.accessor((row) => `${row.type} · ${row.source}`, {
    id: 'source',
    header: 'Type',
    cell: (info) => {
      const tx = info.row.original
      return (
        <span
          className="rounded-chip px-2 py-0.5 text-xs font-semibold whitespace-nowrap"
          style={transactionTypeStyle(tx.type)}
        >
          {TRANSACTION_TYPE_BY_VALUE[tx.type].label} · {tx.source}
        </span>
      )
    },
    meta: { mobile: 'meta' },
  }),
  txHelper.accessor('amount_bam', {
    header: 'Amount',
    sortFn: 'basic',
    cell: (info) => {
      const tx = info.row.original
      return (
        <span className="text-gold-text font-semibold whitespace-nowrap">
          {money(info.getValue<number>())}
          {tx.original_currency !== 'BAM' && tx.original_amount !== null && (
            <span className="text-text-muted ml-1 text-xs font-normal">
              ({tx.original_amount.toFixed(2)} {tx.original_currency})
            </span>
          )}
        </span>
      )
    },
    meta: { mobile: 'value', align: 'right', style: () => NUMERIC_CELL_STYLE },
  }),
]

type TxModalState = { tx?: FinanceTransaction; type: TransactionType } | null

function TransactionModal({
  state,
  onClose,
}: {
  state: NonNullable<TxModalState>
  onClose: () => void
}) {
  const tx = state.tx
  const categoriesQuery = useCategoriesQuery()
  const createCategory = useCreateCategoryMutation()
  const createTx = useCreateTransactionMutation()
  const updateTx = useUpdateTransactionMutation()
  const deleteTx = useDeleteTransactionMutation()

  const [type, setType] = useState<TransactionType>(tx?.type ?? state.type)
  const [merchant, setMerchant] = useState(tx?.merchant ?? '')
  const [amount, setAmount] = useState(tx ? String(tx.amount_bam) : '')
  const [when, setWhen] = useState(() =>
    tx ? toLocalInput(new Date(tx.occurred_at)) : toLocalInput(new Date()),
  )
  const [categoryId, setCategoryId] = useState(tx?.category_id ?? '')
  const [newCategory, setNewCategory] = useState(false)
  const [newCategoryName, setNewCategoryName] = useState('')
  const [newCategoryGroup, setNewCategoryGroup] = useState('lifestyle')

  const pending =
    createTx.isPending || updateTx.isPending || createCategory.isPending || deleteTx.isPending
  const error = createTx.error ?? updateTx.error ?? createCategory.error
  const amountValue = Number(amount)
  const incomplete =
    merchant.trim() === '' ||
    !Number.isFinite(amountValue) ||
    amountValue <= 0 ||
    when === '' ||
    (newCategory && newCategoryName.trim() === '')

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (incomplete || pending) return
    const occurredAt = new Date(when).toISOString()
    try {
      let resolvedCategoryId: string | null = categoryId || null
      if (newCategory) {
        const created = await createCategory.mutateAsync({
          name: newCategoryName.trim(),
          group: type === 'income' ? 'income' : newCategoryGroup,
        })
        resolvedCategoryId = created.id
      }
      if (tx) {
        await updateTx.mutateAsync({
          id: tx.id,
          body: {
            merchant: merchant.trim(),
            amount_bam: amountValue,
            type,
            category_id: resolvedCategoryId,
            occurred_at: occurredAt,
          },
        })
      } else {
        await createTx.mutateAsync({
          type,
          amount_bam: amountValue,
          merchant: merchant.trim(),
          occurred_at: occurredAt,
          category_id: resolvedCategoryId,
          category_name: newCategory ? newCategoryName.trim() : null,
          category_group: newCategory ? (type === 'income' ? 'income' : newCategoryGroup) : null,
        })
      }
      onClose()
    } catch {
      // error renders below; entered values stay
    }
  }

  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      title={tx ? 'Edit transaction' : 'Manual transaction'}
      busy={pending}
      dirty={merchant !== (tx?.merchant ?? '') || amount !== (tx ? String(tx.amount_bam) : '')}
      footer={
        <div className="flex items-center gap-2">
          {tx && (
            <ConfirmButton
              variant="ghost"
              className="text-gold-text"
              confirmLabel="Delete this transaction?"
              disabled={pending}
              onConfirm={() => {
                void deleteTx.mutateAsync(tx.id).then(onClose, () => {})
              }}
            >
              Delete
            </ConfirmButton>
          )}
          <div className="flex-1" />
          <Button type="button" variant="secondary" disabled={pending} onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="tx-form" variant="primary" disabled={incomplete || pending}>
            {pending ? 'Saving…' : tx ? 'Save changes' : 'Add'}
          </Button>
        </div>
      }
    >
      <form
        id="tx-form"
        onSubmit={(event) => void handleSubmit(event)}
        className="flex flex-col gap-4"
      >
        <fieldset disabled={pending} className="grid gap-4 sm:grid-cols-2">
          <label className="field-label">
            Merchant
            <input
              className="field"
              value={merchant}
              onChange={(event) => setMerchant(event.target.value)}
              placeholder="BINGO MARKET"
              autoComplete="off"
            />
          </label>
          <label className="field-label">
            Amount (BAM)
            <input
              className="field"
              type="number"
              min="0.01"
              step="0.01"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              placeholder="42.50"
            />
          </label>
          <label className="field-label">
            Type
            <select
              className="field"
              value={type}
              onChange={(event) => setType(event.target.value as TransactionType)}
            >
              {TRANSACTION_TYPES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <label className="field-label">
            Date & time
            <input
              className="field"
              type="datetime-local"
              value={when}
              onChange={(event) => setWhen(event.target.value)}
            />
          </label>
          <label className="field-label sm:col-span-2">
            Category
            <select
              className="field"
              value={newCategory ? '__new__' : categoryId}
              onChange={(event) => {
                if (event.target.value === '__new__') setNewCategory(true)
                else {
                  setNewCategory(false)
                  setCategoryId(event.target.value)
                }
              }}
            >
              <option value="">Auto (by merchant)</option>
              {(categoriesQuery.data ?? []).map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name} ({category.group})
                </option>
              ))}
              <option value="__new__">+ New category…</option>
            </select>
          </label>
          {newCategory && (
            <>
              <label className="field-label">
                New category name
                <input
                  className="field"
                  value={newCategoryName}
                  onChange={(event) => setNewCategoryName(event.target.value)}
                  placeholder="Coffee & Dining"
                  autoComplete="off"
                />
              </label>
              <label className="field-label">
                Group
                <select
                  className="field"
                  value={type === 'income' ? 'income' : newCategoryGroup}
                  disabled={type === 'income'}
                  onChange={(event) => setNewCategoryGroup(event.target.value)}
                >
                  {GROUP_OPTIONS.map((group) => (
                    <option key={group} value={group}>
                      {group}
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}
        </fieldset>
        {error && (
          <p role="alert" className="text-gold-text text-sm">
            Could not save ({error.message}).
          </p>
        )}
      </form>
    </Modal>
  )
}

function Pager({
  page,
  pageCount,
  total,
  disabled,
  onPage,
}: {
  page: number
  pageCount: number
  total: number
  disabled: boolean
  onPage: (page: number) => void
}) {
  return (
    <div className="mt-3 flex items-center justify-between">
      <Button
        type="button"
        variant="secondary"
        size="sm"
        disabled={page === 0 || disabled}
        onClick={() => onPage(page - 1)}
      >
        Previous
      </Button>
      <span className="text-text-muted text-xs" aria-live="polite">
        Page {page + 1} of {pageCount} • {total} {total === 1 ? 'transaction' : 'transactions'}
      </span>
      <Button
        type="button"
        variant="secondary"
        size="sm"
        disabled={page >= pageCount - 1 || disabled}
        onClick={() => onPage(page + 1)}
      >
        Next
      </Button>
    </div>
  )
}

/**
 * Finances route (below Body in the nav): manual entry, live charts from
 * the transactions table, subscriptions, and the transaction history.
 * Daily/weekly/monthly agent reviews run as jobs (Process now below the
 * charts, or cron/CLI) and surface through Neuro, not through this page.
 */
export function FinancesPage() {
  const isDesktop = useMediaQuery('(min-width: 768px)')
  const today = useMemo(() => new Date(), [])
  const [period, setPeriod] = useState('30')
  const days = Number(period)
  const rangeStart = toInputDate(addDays(today, -(days - 1)))
  const rangeEnd = toInputDate(today)

  const summaryQuery = useFinanceSummaryQuery(rangeEnd)
  const dayStatsQuery = useDayStatsQuery(rangeStart, rangeEnd, true)
  const groupStatsQuery = useGroupStatsQuery(rangeStart, rangeEnd, true)
  const runJobMutation = useRunFinanceJobMutation()

  const [page, setPage] = useState(0)
  const desktopTx = useTransactionsQuery(DESKTOP_PAGE_SIZE, page * DESKTOP_PAGE_SIZE, isDesktop)
  const mobileTx = useTransactionsInfiniteQuery(MOBILE_PAGE_SIZE, !isDesktop)
  const txRows = useMemo(
    () =>
      isDesktop
        ? (desktopTx.data?.items ?? [])
        : (mobileTx.data?.pages.flatMap((p) => p.items) ?? []),
    [isDesktop, desktopTx.data, mobileTx.data],
  )
  const txTotal = isDesktop ? (desktopTx.data?.total ?? 0) : (mobileTx.data?.pages[0]?.total ?? 0)
  const pageCount = Math.max(1, Math.ceil(txTotal / DESKTOP_PAGE_SIZE))
  if (isDesktop && desktopTx.data && page >= pageCount) setPage(pageCount - 1)

  const [txModal, setTxModal] = useState<TxModalState>(null)

  const balance = summaryQuery.data?.current_balance_bam

  return (
    <PageContainer>
      <AddCardButton
        title="Manual transaction"
        className="min-h-32"
        onClick={() => setTxModal({ type: 'expense' })}
      />

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <GlassPanel variant="card" padding="md">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="font-heading text-text text-base font-semibold">Cash flow</p>
              {balance !== null && balance !== undefined && (
                <p className="text-text-muted text-xs">Balance {money(balance)} BAM</p>
              )}
            </div>
            <SegmentedPill
              options={PERIOD_OPTIONS}
              value={period}
              onChange={setPeriod}
              ariaLabel="Chart period"
              className="w-44"
            />
          </div>
          <Suspense fallback={<Skeleton className="bg-secondary h-56 w-full" />}>
            {dayStatsQuery.isPending ? (
              <Skeleton className="bg-secondary h-56 w-full" aria-busy="true" />
            ) : dayStatsQuery.isError ? (
              <p role="alert" className="text-gold-text text-sm">
                Could not load expenses ({dayStatsQuery.error.message}).
              </p>
            ) : (
              <ExpenseTrendChart points={dayStatsQuery.data.points} />
            )}
          </Suspense>
        </GlassPanel>

        <GlassPanel variant="card" padding="md">
          <p className="font-heading text-text mb-3 text-base font-semibold">Spending by group</p>
          <Suspense fallback={<Skeleton className="bg-secondary h-56 w-full" />}>
            {groupStatsQuery.isPending ? (
              <Skeleton className="bg-secondary h-56 w-full" aria-busy="true" />
            ) : groupStatsQuery.isError ? (
              <p role="alert" className="text-gold-text text-sm">
                Could not load groups ({groupStatsQuery.error.message}).
              </p>
            ) : groupStatsQuery.data.points.length === 0 ? (
              <p className="text-text-muted text-sm">No spending in this period yet.</p>
            ) : (
              <GroupBarsChart points={groupStatsQuery.data.points} />
            )}
          </Suspense>
        </GlassPanel>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-end gap-3">
        {runJobMutation.data && (
          <p role="status" className="text-text-muted text-xs">
            {runJobMutation.data.job_key}: {runJobMutation.data.status}
            {typeof runJobMutation.data.output.outcome === 'string'
              ? ` — ${runJobMutation.data.output.outcome}`
              : ''}
          </p>
        )}
        {runJobMutation.isError && (
          <p role="alert" className="text-gold-text text-sm">
            Processing failed ({runJobMutation.error.message}).
          </p>
        )}
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={runJobMutation.isPending}
          onClick={() => runJobMutation.mutate('daily')}
        >
          {runJobMutation.isPending ? 'Processing…' : 'Process now'}
        </Button>
      </div>

      <hr className="rule-fade my-8" />

      <PageSection title="Transactions">
        <DataTable
          columns={txColumns}
          data={txRows}
          loading={isDesktop ? desktopTx.isPending : mobileTx.isPending}
          error={
            isDesktop
              ? desktopTx.isError
                ? `Could not load transactions (${desktopTx.error.message}).`
                : null
              : mobileTx.isError
                ? `Could not load transactions (${mobileTx.error.message}).`
                : null
          }
          emptyText="No transactions yet. Add your first expense above."
          onRowClick={(tx) => setTxModal({ tx, type: tx.type })}
          enableSorting={isDesktop && pageCount === 1}
          getRowId={(row) => row.id}
        />
        {isDesktop ? (
          <Pager
            page={page}
            pageCount={pageCount}
            total={txTotal}
            disabled={desktopTx.isPending}
            onPage={setPage}
          />
        ) : (
          mobileTx.hasNextPage && (
            <div className="mt-3 flex justify-center">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={mobileTx.isFetchingNextPage}
                onClick={() => void mobileTx.fetchNextPage()}
              >
                {mobileTx.isFetchingNextPage ? 'Loading…' : 'Load more'}
              </Button>
            </div>
          )
        )}
      </PageSection>

      {txModal && <TransactionModal state={txModal} onClose={() => setTxModal(null)} />}
    </PageContainer>
  )
}
