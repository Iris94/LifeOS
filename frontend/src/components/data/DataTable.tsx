import { useEffect, useState } from 'react'
import { flexRender, type RowData, type SortingState } from '@tanstack/react-table'
import {
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useLegacyTable,
  type LegacyColumnDef,
  type LegacyRow,
} from '@tanstack/react-table/legacy'
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useMediaQuery } from '@/hooks/useMediaQuery'
import { cn } from '@/lib/utils'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { DataCardList } from './DataCardList'
import type { DataColumnDef, DataTableProps } from './types'

const ALIGN_CLASS = {
  left: 'text-left',
  right: 'text-right',
  center: 'text-center',
} as const

const BREAKPOINT_QUERY = {
  sm: '(max-width: 639px)',
  md: '(max-width: 767px)',
} as const

/**
 * Generic table: shadcn Table on desktop, DataCardList below the breakpoint.
 * Only one of the two renderings is mounted (chosen via useMediaQuery).
 */
export function DataTable<T extends RowData>({
  columns,
  data,
  loading = false,
  emptyText = 'No data.',
  onRowClick,
  getRowId,
  enableSorting = true,
  pageSize,
  mobileBreakpoint = 'md',
}: DataTableProps<T>) {
  const isMobile = useMediaQuery(BREAKPOINT_QUERY[mobileBreakpoint])
  const [sorting, setSorting] = useState<SortingState>([])
  const [pagination, setPagination] = useState({
    pageIndex: 0,
    pageSize: pageSize ?? Math.max(1, data.length),
  })

  useEffect(() => {
    setPagination({ pageIndex: 0, pageSize: pageSize ?? Math.max(1, data.length) })
    // Reset only when the page size prop changes, not on every data fetch.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pageSize])

  const table = useLegacyTable<T>({
    columns: columns as unknown as LegacyColumnDef<T, unknown>[],
    data,
    state: { sorting, pagination },
    onSortingChange: setSorting,
    onPaginationChange: setPagination,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    enableSorting,
    getRowId: getRowId ? (original) => getRowId(original) : undefined,
  })

  if (loading) {
    return (
      <GlassPanel padding="sm" aria-busy="true" className="flex flex-col gap-2.5">
        {Array.from({ length: 5 }).map((_, index) => (
          <Skeleton key={index} className="h-11 w-full bg-(--glass-bg)" />
        ))}
      </GlassPanel>
    )
  }

  const rows = table.getRowModel().rows as unknown as LegacyRow<T>[]

  if (isMobile) {
    return (
      <DataCardList columns={columns} rows={rows} emptyText={emptyText} onRowClick={onRowClick} />
    )
  }

  const pageCount = table.getPageCount()

  return (
    <GlassPanel padding="sm">
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            {table.getHeaderGroups().map((headerGroup) => (
              <TableRow
                key={headerGroup.id}
                className="border-(--glass-border) hover:bg-transparent"
              >
                {headerGroup.headers.map((header) => {
                  const meta = (header.column.columnDef as DataColumnDef<T>).meta
                  const sorted = header.column.getIsSorted()
                  const canSort = enableSorting && header.column.getCanSort()
                  return (
                    <TableHead
                      key={header.id}
                      aria-sort={
                        sorted === 'asc'
                          ? 'ascending'
                          : sorted === 'desc'
                            ? 'descending'
                            : undefined
                      }
                      className={cn(
                        'text-(--text-subtle)',
                        meta?.align && ALIGN_CLASS[meta.align],
                        meta?.className,
                      )}
                    >
                      {header.isPlaceholder ? null : canSort ? (
                        <button
                          type="button"
                          className={cn(
                            'inline-flex min-h-11 items-center gap-1 font-medium text-(--text-subtle) hover:text-(--text)',
                            meta?.align === 'right' && 'flex-row-reverse',
                          )}
                          onClick={() => header.column.toggleSorting(sorted === 'asc')}
                        >
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          {sorted === 'asc' ? (
                            <ArrowUp className="size-3.5" aria-hidden="true" />
                          ) : sorted === 'desc' ? (
                            <ArrowDown className="size-3.5" aria-hidden="true" />
                          ) : (
                            <ArrowUpDown className="size-3.5 opacity-60" aria-hidden="true" />
                          )}
                        </button>
                      ) : (
                        flexRender(header.column.columnDef.header, header.getContext())
                      )}
                    </TableHead>
                  )
                })}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {rows.length === 0 ? (
              <TableRow className="border-(--glass-border) hover:bg-transparent">
                <TableCell
                  colSpan={columns.length}
                  className="py-8 text-center text-(--text-muted)"
                >
                  {emptyText}
                </TableCell>
              </TableRow>
            ) : (
              rows.map((row) => (
                <TableRow
                  key={row.id}
                  onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                  className={cn(
                    'border-(--glass-border) hover:bg-(--glass-bg)',
                    onRowClick && 'cursor-pointer',
                  )}
                >
                  {row.getAllCells().map((cell) => {
                    const meta = (cell.column.columnDef as DataColumnDef<T>).meta
                    return (
                      <TableCell
                        key={cell.id}
                        className={cn(
                          'text-(--text-muted)',
                          meta?.align && ALIGN_CLASS[meta.align],
                          meta?.className,
                        )}
                      >
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </TableCell>
                    )
                  })}
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {pageSize !== undefined && pageCount > 1 && (
        <div className="mt-3 flex items-center justify-between">
          <span className="text-[13px] text-(--text-faint)">
            Page {table.getState().pagination.pageIndex + 1} of {pageCount}
          </span>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="glass"
              size="icon"
              aria-label="Previous page"
              disabled={!table.getCanPreviousPage()}
              onClick={() => table.previousPage()}
            >
              <ChevronLeft />
            </Button>
            <Button
              type="button"
              variant="glass"
              size="icon"
              aria-label="Next page"
              disabled={!table.getCanNextPage()}
              onClick={() => table.nextPage()}
            >
              <ChevronRight />
            </Button>
          </div>
        </div>
      )}
    </GlassPanel>
  )
}
