import { useDeferredValue, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { LoadMore, Pager } from '@/components/data/Paging'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { LAPTOP_QUERY, useMediaQuery } from '@/hooks/useMediaQuery'
import {
  useDeleteTransactionMutation,
  useTransactionsInfiniteQuery,
  useTransactionsQuery,
} from './api'
import { monthLabel, shiftMonth } from './display'
import type { Transaction } from './schemas'
import { TransactionsTable } from './TransactionsTable'
import { InlineError } from '@/components/feedback/InlineError'

const DESKTOP_PAGE_SIZE = 10
const MOBILE_PAGE_SIZE = 10

/** One month of the table: 10 rows a page everywhere (server-side paging —
 * the client only ever holds one page of rows). */
export function TransactionsSection({
  currentMonth,
  onEdit,
  onMonthly,
}: {
  currentMonth: string
  onEdit: (row: Transaction) => void
  onMonthly: (row: Transaction) => void
}) {
  const isDesktop = useMediaQuery(LAPTOP_QUERY)
  const [month, setMonth] = useState(currentMonth)
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(0)
  const query = useDeferredValue(search.trim())
  const remove = useDeleteTransactionMutation()

  const paged = useTransactionsQuery(
    month,
    query,
    DESKTOP_PAGE_SIZE,
    page * DESKTOP_PAGE_SIZE,
    isDesktop,
  )
  const endless = useTransactionsInfiniteQuery(month, query, MOBILE_PAGE_SIZE, !isDesktop)
  const source = isDesktop ? paged : endless
  const rows = isDesktop
    ? (paged.data?.items ?? [])
    : (endless.data?.pages.flatMap((item) => item.items) ?? [])
  const total = paged.data?.total ?? 0
  const pageCount = Math.max(1, Math.ceil(total / DESKTOP_PAGE_SIZE))
  // Deleting the last row of a page must not leave an empty one.
  if (isDesktop && paged.data && !paged.isPlaceholderData && page >= pageCount) {
    setPage(pageCount - 1)
  }

  const showMonth = (next: string) => {
    setMonth(next)
    setPage(0)
  }

  return (
    <PageSection title="Transactions" className="col-span-12">
      <div className="mt-2 mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Previous month"
            onClick={() => showMonth(shiftMonth(month, -1))}
          >
            <ChevronLeft />
          </Button>
          <span aria-live="polite" className="text-text w-36 text-center text-sm font-semibold">
            {monthLabel(month)}
          </span>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Next month"
            disabled={month >= currentMonth}
            onClick={() => showMonth(shiftMonth(month, 1))}
          >
            <ChevronRight />
          </Button>
        </div>
        <Input
          type="search"
          className="laptop:w-72"
          aria-label="Search this month"
          placeholder="Search this month"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value)
            setPage(0)
          }}
        />
      </div>
      {remove.error && (
        <InlineError className="mb-3">
          Could not delete it ({remove.error.message}).
        </InlineError>
      )}
      <TransactionsTable
        rows={rows}
        loading={source.isPending}
        error={source.isError ? `Could not load transactions (${source.error.message}).` : null}
        emptyText={query ? 'No transaction matches this search.' : 'No transactions this month.'}
        sortable={isDesktop && pageCount === 1}
        onEdit={onEdit}
        onMonthly={onMonthly}
        onDelete={remove.mutate}
      />
      {isDesktop && pageCount > 1 && (
        <Pager
          page={page}
          pageCount={pageCount}
          total={total}
          noun={['transaction', 'transactions']}
          disabled={paged.isFetching}
          onPage={setPage}
        />
      )}
      {!isDesktop && endless.hasNextPage && (
        <LoadMore
          fetching={endless.isFetchingNextPage}
          onLoad={() => void endless.fetchNextPage()}
        />
      )}
    </PageSection>
  )
}
