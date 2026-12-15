import { flexRender, type RowData } from '@tanstack/react-table'
import type { LegacyRow } from '@tanstack/react-table/legacy'
import { cn } from '@/lib/utils'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import type { DataColumnDef } from './types'

interface DataCardListProps<T extends RowData> {
  columns: DataColumnDef<T>[]
  rows: LegacyRow<T>[]
  emptyText?: string
  onRowClick?: (row: T) => void
  className?: string
}

function columnId<T extends RowData>(column: DataColumnDef<T>, index: number): string {
  if (column.id) return column.id
  const accessorKey = (column as { accessorKey?: unknown }).accessorKey
  if (typeof accessorKey === 'string') return accessorKey
  return String(index)
}

function headerLabel<T extends RowData>(column: DataColumnDef<T>): string | null {
  return typeof column.header === 'string' ? column.header : null
}

/** Mobile rendering of DataTable: one card per row, driven by column meta. */
export function DataCardList<T extends RowData>({
  columns,
  rows,
  emptyText = 'No data.',
  onRowClick,
  className,
}: DataCardListProps<T>) {
  if (rows.length === 0) {
    return <p className="py-6 text-center text-sm text-(--text-muted)">{emptyText}</p>
  }

  const renderCell = (row: LegacyRow<T>, column: DataColumnDef<T>, index: number) => {
    const cell = row
      .getAllCells()
      .find((candidate) => candidate.column.id === columnId(column, index))
    if (!cell) return null
    return flexRender(cell.column.columnDef.cell, cell.getContext())
  }

  return (
    <div className={cn('flex flex-col gap-3', className)}>
      {rows.map((row) => {
        const titleColumn = columns.find((c) => c.meta?.mobile === 'title')
        const valueColumn = columns.find((c) => c.meta?.mobile === 'value')
        const subtitleColumn = columns.find((c) => c.meta?.mobile === 'subtitle')
        const metaColumns = columns.filter((c) => c.meta?.mobile === 'meta')
        const pairColumns = columns.filter((c) => !c.meta?.mobile)

        return (
          <GlassPanel
            key={row.id}
            padding="sm"
            onClick={onRowClick ? () => onRowClick(row.original) : undefined}
            className={onRowClick ? 'cursor-pointer' : undefined}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                {titleColumn && (
                  <p className="text-base font-semibold text-(--text)">
                    {renderCell(row, titleColumn, columns.indexOf(titleColumn))}
                  </p>
                )}
                {subtitleColumn && (
                  <p className="mt-0.5 text-sm text-(--text-muted)">
                    {renderCell(row, subtitleColumn, columns.indexOf(subtitleColumn))}
                  </p>
                )}
              </div>
              {valueColumn && (
                <div className="shrink-0 text-lg font-bold">
                  {renderCell(row, valueColumn, columns.indexOf(valueColumn))}
                </div>
              )}
            </div>

            {metaColumns.length > 0 && (
              <p className="mt-1.5 flex flex-wrap gap-x-3 text-[13px] text-(--text-faint)">
                {metaColumns.map((column) => (
                  <span key={columnId(column, columns.indexOf(column))}>
                    {renderCell(row, column, columns.indexOf(column))}
                  </span>
                ))}
              </p>
            )}

            {pairColumns.length > 0 && (
              <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 border-t border-(--glass-border) pt-3">
                {pairColumns.map((column) => (
                  <div key={columnId(column, columns.indexOf(column))}>
                    <dt className="text-[13px] text-(--text-faint)">
                      {headerLabel(column) ?? columnId(column, columns.indexOf(column))}
                    </dt>
                    <dd className="text-sm text-(--text)">
                      {renderCell(row, column, columns.indexOf(column))}
                    </dd>
                  </div>
                ))}
              </dl>
            )}
          </GlassPanel>
        )
      })}
    </div>
  )
}
