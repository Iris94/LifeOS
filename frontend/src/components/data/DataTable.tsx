import { useMemo, useState, type CSSProperties, type KeyboardEvent } from 'react'
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from 'lucide-react'
import {
  createColumnHelper,
  createSortedRowModel,
  rowSortingFeature,
  sortFn_alphanumeric,
  sortFn_basic,
  sortFn_datetime,
  sortFn_text,
  tableFeatures,
  useTable,
  type ColumnDef,
  type RowData,
  type SortingState,
} from '@tanstack/react-table'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { LAPTOP_QUERY, useMediaQuery } from '@/hooks/useMediaQuery'
import { cn } from '@/lib/utils'
import { InlineError } from '@/components/feedback/InlineError'

export type DataTableMobileRole = 'title' | 'subtitle' | 'value' | 'meta' | 'actions' | 'hidden'

export interface DataTableColumnMeta {
  /** Role of the column inside a mobile card. */
  mobile?: DataTableMobileRole
  align?: 'left' | 'right' | 'center'
  className?: string
  /**
   * Per-row cell style (e.g. a workout's colour edge, the primary tint
   * of a numeric column). Applied to the <td> on desktop and to the
   * title/value block of the mobile card.
   */
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- rows are caller-defined
  style?: (row: any) => CSSProperties | undefined
}

const features = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  sortFns: {
    alphanumeric: sortFn_alphanumeric,
    basic: sortFn_basic,
    datetime: sortFn_datetime,
    text: sortFn_text,
  },
  columnMeta: {} as DataTableColumnMeta,
})

export type DataTableFeatures = typeof features
export type DataTableColumnDef<TData extends RowData> = ColumnDef<
  DataTableFeatures,
  TData,
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- columns carry mixed value types
  any
>

/** Column helper bound to this table's feature set, for callers' columns. */
export function createDataTableColumnHelper<TData extends RowData>() {
  return createColumnHelper<DataTableFeatures, TData>()
}

interface DataTableProps<TData extends RowData> {
  columns: DataTableColumnDef<TData>[]
  data: TData[]
  loading?: boolean
  /** Error message; when set, the error state replaces the table. */
  error?: string | null
  emptyText?: string
  onRowClick?: (row: TData) => void
  getRowId?: (row: TData) => string
  enableSorting?: boolean
  /** Client page size; undefined means no pagination. Server-paged callers
   * (History) page outside and leave this unset. */
  pageSize?: number
}

function alignClass(align?: string): string {
  if (align === 'right') return 'text-right'
  if (align === 'center') return 'text-center'
  return 'text-left'
}

/**
 * One generic table (BODY_SPEC 4.6): a real <table> from laptops up,
 * one card per row below it — only one view is rendered, chosen by media
 * query, from the same column definitions. Rows open on click and keyboard.
 * Loading, error and empty states are part of the component; it knows
 * nothing about what the rows are.
 */
export function DataTable<TData extends RowData>({
  columns,
  data,
  loading = false,
  error = null,
  emptyText = 'No data yet.',
  onRowClick,
  getRowId,
  enableSorting = true,
  pageSize,
}: DataTableProps<TData>) {
  const [sorting, setSorting] = useState<SortingState>([])
  const [page, setPage] = useState(0)
  const isDesktop = useMediaQuery(LAPTOP_QUERY)

  const table = useTable({
    features,
    columns,
    data,
    state: { sorting },
    onSortingChange: setSorting,
    enableSorting,
    ...(getRowId ? { getRowId: (row: TData) => getRowId(row) } : {}),
  })

  const rows = useMemo(() => table.getRowModel().rows, [table])
  const pageCount = pageSize ? Math.max(1, Math.ceil(rows.length / pageSize)) : 1
  const safePage = Math.min(page, pageCount - 1)
  const visibleRows = pageSize
    ? rows.slice(safePage * pageSize, safePage * pageSize + pageSize)
    : rows

  const rowHandlers = (row: TData) =>
    onRowClick
      ? {
          tabIndex: 0,
          onClick: () => onRowClick(row),
          onKeyDown: (event: KeyboardEvent) => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault()
              onRowClick(row)
            }
          },
        }
      : {}

  const pager =
    pageSize && rows.length > pageSize ? (
      <div className="flex items-center justify-between px-4 py-3">
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={safePage === 0}
          onClick={() => setPage(safePage - 1)}
        >
          <ChevronLeft aria-hidden="true" />
          Previous
        </Button>
        <span className="text-text-muted text-xs" aria-live="polite">
          Page {safePage + 1} of {pageCount}
        </span>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={safePage >= pageCount - 1}
          onClick={() => setPage(safePage + 1)}
        >
          Next
          <ChevronRight aria-hidden="true" />
        </Button>
      </div>
    ) : null

  if (loading) {
    return (
      <GlassPanel
        variant="card"
        padding="md"
        className="flex flex-col gap-2"
        role="status"
        aria-label="Loading"
        aria-busy="true"
      >
        {[0, 1, 2].map((index) => (
          <Skeleton key={index} className="bg-secondary h-10 w-full" />
        ))}
      </GlassPanel>
    )
  }

  if (error !== null) {
    return (
      <GlassPanel variant="card" padding="md">
        <InlineError>{error}</InlineError>
      </GlassPanel>
    )
  }

  if (data.length === 0) {
    return (
      <GlassPanel variant="card" padding="md">
        <p className="text-text-muted text-sm">{emptyText}</p>
      </GlassPanel>
    )
  }

  if (!isDesktop) {
    return (
      <div className="flex flex-col gap-3">
        {visibleRows.map((row) => {
          const cells = row.getAllCells()
          const byRole = (role: DataTableMobileRole) =>
            cells.filter((cell) => cell.column.columnDef.meta?.mobile === role)
          const unroled = cells.filter((cell) => !cell.column.columnDef.meta?.mobile)
          const titles = byRole('title')
          const values = byRole('value')
          const subtitles = byRole('subtitle')
          const actions = byRole('actions')
          // Without their header an empty value is just a stray dash.
          const metas = byRole('meta').filter(
            (cell) => cell.getValue() !== undefined && cell.getValue() !== '',
          )

          return (
            <GlassPanel
              key={row.id}
              variant="card"
              padding="md"
              className={cn(
                'flex flex-col gap-1',
                onRowClick && 'shadow-raised-card cursor-pointer',
              )}
              {...rowHandlers(row.original)}
            >
              {(titles.length > 0 || values.length > 0) && (
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    {titles.map((cell) => {
                      const style = cell.column.columnDef.meta?.style?.(row.original)
                      return (
                        <div
                          key={cell.id}
                          style={style}
                          className={cn(
                            'font-heading text-text truncate text-base font-semibold',
                            style && '-ml-2 w-fit max-w-full rounded-md px-2 py-0.5',
                          )}
                        >
                          <table.FlexRender cell={cell} />
                        </div>
                      )
                    })}
                  </div>
                  <div className="shrink-0 text-right">
                    {values.map((cell) => {
                      const style = cell.column.columnDef.meta?.style?.(row.original)
                      return (
                        <div
                          key={cell.id}
                          style={style}
                          className={cn(
                            'text-text text-sm font-semibold',
                            style && 'rounded-md px-2 py-1',
                          )}
                        >
                          <table.FlexRender cell={cell} />
                        </div>
                      )
                    })}
                  </div>
                </div>
              )}
              {subtitles.map((cell) => (
                <div key={cell.id} className="text-text-muted text-sm">
                  <table.FlexRender cell={cell} />
                </div>
              ))}
              {unroled.length > 0 && (
                <div className="grid grid-cols-2 gap-x-3 gap-y-1">
                  {unroled.map((cell) => (
                    <p key={cell.id} className="text-text text-sm">
                      <span className="text-text-muted">
                        {typeof cell.column.columnDef.header === 'string'
                          ? `${cell.column.columnDef.header}: `
                          : ''}
                      </span>
                      <table.FlexRender cell={cell} />
                    </p>
                  ))}
                </div>
              )}
              {metas.length > 0 && (
                <div className="text-text-muted flex flex-wrap gap-x-3 text-xs">
                  {metas.map((cell) => (
                    <span key={cell.id}>
                      <table.FlexRender cell={cell} />
                    </span>
                  ))}
                </div>
              )}
              {actions.map((cell) => (
                <div key={cell.id} className="-mr-2 -mb-2 flex justify-end">
                  <table.FlexRender cell={cell} />
                </div>
              ))}
            </GlassPanel>
          )
        })}
        {pager}
      </div>
    )
  }

  return (
    <GlassPanel variant="table" padding="none" className="overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-sm">
          <thead className="bg-table-head">
            {table.getHeaderGroups().map((group) => (
              <tr key={group.id}>
                {group.headers.map((header) => {
                  const sorted = header.column.getIsSorted()
                  const meta = header.column.columnDef.meta
                  return (
                    <th
                      key={header.id}
                      aria-sort={
                        sorted === 'asc' ? 'ascending' : sorted === 'desc' ? 'descending' : 'none'
                      }
                      className={cn(
                        'font-heading border-table-line text-on-table-head border-b px-4 py-3 text-xs font-semibold tracking-[0.14em] uppercase',
                        alignClass(meta?.align),
                        // CRUD actions column hugs its buttons instead of
                        // absorbing leftover table width.
                        meta?.mobile === 'actions' && 'w-px whitespace-nowrap',
                        meta?.className,
                      )}
                    >
                      {header.isPlaceholder ? null : enableSorting && header.column.getCanSort() ? (
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          className={cn(
                            'inline-flex items-center gap-1.5',
                            meta?.align === 'right' && 'flex-row-reverse',
                          )}
                        >
                          <table.FlexRender header={header} />
                          {sorted === 'asc' ? (
                            <ArrowUp aria-hidden="true" className="text-gold size-3.5" />
                          ) : sorted === 'desc' ? (
                            <ArrowDown aria-hidden="true" className="text-gold size-3.5" />
                          ) : (
                            <ArrowUpDown aria-hidden="true" className="size-3.5" />
                          )}
                        </button>
                      ) : (
                        <table.FlexRender header={header} />
                      )}
                    </th>
                  )
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {visibleRows.map((row) => (
              <tr
                key={row.id}
                className={cn(
                  'border-table-line border-b last:border-b-0',
                  onRowClick && 'hover:bg-secondary-hover cursor-pointer',
                )}
                {...rowHandlers(row.original)}
              >
                {row.getAllCells().map((cell) => {
                  const meta = cell.column.columnDef.meta
                  return (
                    <td
                      key={cell.id}
                      style={meta?.style?.(cell.row.original)}
                      className={cn(
                        'text-text px-4 py-3',
                        alignClass(meta?.align),
                        meta?.mobile === 'actions' && 'w-px whitespace-nowrap',
                        meta?.className,
                      )}
                    >
                      <table.FlexRender cell={cell} />
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pager}
    </GlassPanel>
  )
}
