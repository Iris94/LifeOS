import type { RowData } from '@tanstack/react-table'
import type { LegacyColumnDef } from '@tanstack/react-table/legacy'

export type MobileRole = 'title' | 'subtitle' | 'value' | 'meta' | 'hidden'

export interface DataColumnMeta {
  mobile?: MobileRole
  align?: 'left' | 'right' | 'center'
  className?: string
}

/**
 * Column definition for DataTable: a TanStack Table legacy column def
 * (the latest package still ships the v8-compatible API under /legacy)
 * plus the mobile-card metadata the spec requires.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type DataColumnDef<TData extends RowData> = LegacyColumnDef<TData, any> & {
  meta?: DataColumnMeta
}

interface DataTableProps<TData extends RowData> {
  columns: DataColumnDef<TData>[]
  data: TData[]
  loading?: boolean
  emptyText?: string
  onRowClick?: (row: TData) => void
  getRowId?: (row: TData) => string
  enableSorting?: boolean
  pageSize?: number
  mobileBreakpoint?: 'sm' | 'md'
}

export type { DataTableProps }
