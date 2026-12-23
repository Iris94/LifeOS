import { useMemo } from 'react'
import { MessageSquareText, Pencil, Repeat, Trash2 } from 'lucide-react'
import { createDataTableColumnHelper, DataTable } from '@/components/data/DataTable'
import { Dot } from '@/components/charts/SliceList'
import { Button } from '@/components/ui/button'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { flatTint } from '@/components/widgets/facet'
import { NUMERIC_CELL_STYLE } from '@/features/body/workoutAppearance'
import { formatDayMonth } from '@/lib/format'
import { kindLabel, money, TYPE_COLOR, TYPE_LABEL } from './display'
import type { Transaction } from './schemas'

interface TransactionsTableProps {
  rows: Transaction[]
  loading: boolean
  error: string | null
  emptyText: string
  /** Off while the rows are only one page of more. */
  sortable: boolean
  onEdit: (row: Transaction) => void
  onRepeat: (row: Transaction) => void
  onDelete: (id: string) => void
}

/** The type's colour as one flat tint, halved while the row is only expected. */
function typeWash(row: Transaction) {
  return { backgroundImage: flatTint(TYPE_COLOR[row.type], row.status === 'completed' ? 18 : 9) }
}

const SOURCE_LABELS: Record<Transaction['source'], string> = {
  manual: 'Manual',
  sms: 'SMS',
  system: 'System',
}

/** SMS arrivals are the bank talking, not the user typing: say so loudly. */
function SourceCell({ source }: { source: Transaction['source'] }) {
  if (source === 'sms') {
    return (
      <span className="bg-selected text-on-selected inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-bold tracking-wide whitespace-nowrap uppercase">
        <MessageSquareText aria-hidden="true" className="size-3" />
        SMS
      </span>
    )
  }
  return <span className="text-text-muted">{SOURCE_LABELS[source]}</span>
}

function statusLabel(row: Transaction): string {
  if (row.status === 'expected') return 'Expected'
  if (row.status === 'skipped') return 'Skipped'
  if (row.type === 'income') return 'Received'
  return row.type === 'savings' ? 'Saved' : 'Paid'
}

const helper = createDataTableColumnHelper<Transaction>()

export function TransactionsTable({
  rows,
  loading,
  error,
  emptyText,
  sortable,
  onEdit,
  onRepeat,
  onDelete,
}: TransactionsTableProps) {
  const columns = useMemo(
    () => [
      helper.accessor('at', {
        header: 'Date',
        sortFn: 'text',
        // Day only in the table; the exact time stays in the database.
        cell: (info) => (
          <span className="whitespace-nowrap">
            {formatDayMonth(info.row.original.at.slice(0, 10))}
          </span>
        ),
        meta: { mobile: 'subtitle' },
      }),
      helper.accessor('title', {
        header: 'Title',
        sortFn: 'alphanumeric',
        meta: { mobile: 'title' },
      }),
      helper.accessor('category', {
        header: 'Category',
        sortFn: 'alphanumeric',
        meta: { mobile: 'subtitle' },
      }),
      helper.accessor('type', {
        header: 'Type',
        sortFn: 'alphanumeric',
        cell: (info) => (
          <span className="inline-flex items-center gap-2 whitespace-nowrap">
            <Dot
              color={TYPE_COLOR[info.row.original.type]}
              expected={info.row.original.status !== 'completed'}
            />
            {TYPE_LABEL[info.row.original.type]}
          </span>
        ),
        meta: { mobile: 'meta', style: typeWash },
      }),
      helper.accessor(kindLabel, {
        id: 'kind',
        header: 'Kind',
        sortFn: 'alphanumeric',
        meta: { mobile: 'meta' },
      }),
      helper.accessor(statusLabel, {
        id: 'status',
        header: 'Status',
        sortFn: 'alphanumeric',
        meta: { mobile: 'meta' },
      }),
      helper.accessor('source', {
        header: 'Source',
        sortFn: 'alphanumeric',
        cell: (info) => <SourceCell source={info.row.original.source} />,
        meta: { mobile: 'meta' },
      }),
      helper.accessor('amount', {
        header: 'Amount',
        sortFn: 'basic',
        cell: (info) => (
          <span className="text-gold-text font-semibold whitespace-nowrap tabular-nums">
            {money(info.row.original.amount)}
          </span>
        ),
        meta: { mobile: 'value', align: 'right', style: () => NUMERIC_CELL_STYLE },
      }),
      helper.display({
        id: 'actions',
        header: () => <span className="sr-only">Actions</span>,
        cell: (info) => {
          const row = info.row.original
          return (
            <div className="flex items-center justify-end gap-1">
              {!row.repeats && row.kind !== 'planned' && row.type !== 'savings' && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  className="action-repeat"
                  aria-label={`Repeat ${row.title}`}
                  title="Repeat monthly or yearly"
                  onClick={() => onRepeat(row)}
                >
                  <Repeat />
                </Button>
              )}
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                className="action-edit"
                aria-label={`Edit ${row.title}`}
                title="Edit"
                onClick={() => onEdit(row)}
              >
                <Pencil />
              </Button>
              {row.closes_month === null && (
                <ConfirmButton
                  variant="ghost"
                  size="icon-sm"
                  className="action-delete"
                  aria-label={`Delete ${row.title}`}
                  title="Delete"
                  confirmLabel="Delete?"
                  onConfirm={() => onDelete(row.id)}
                >
                  <Trash2 />
                </ConfirmButton>
              )}
            </div>
          )
        },
        meta: { mobile: 'actions', align: 'right' },
      }),
    ],
    [onEdit, onRepeat, onDelete],
  )

  return (
    <DataTable
      columns={columns}
      data={rows}
      loading={loading}
      error={error}
      getRowId={(row) => row.id}
      emptyText={emptyText}
      enableSorting={sortable}
    />
  )
}
