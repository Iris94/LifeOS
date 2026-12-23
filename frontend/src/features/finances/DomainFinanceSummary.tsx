import { useState } from 'react'
import { Pencil } from 'lucide-react'

import { InlineError } from '@/components/feedback/InlineError'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Card } from '@/components/widgets/Card'
import { formatDayMonth } from '@/lib/format'
import { useDomainEntriesQuery } from './api'
import { kindLabel, TYPE_LABEL, money } from './display'
import type { LinkableDomain, Transaction } from './schemas'
import { TransactionModal } from './TransactionModal'

/**
 * This month's finance rows tagged with the domain, shown where the
 * domain lives. Read-only summary cards (editing happens in the shared
 * TransactionModal, deleting in Finances) — the section renders only
 * when tagged rows exist; there is no connect toggle and no separate
 * table per domain.
 */
export function DomainFinanceSummary({ domain }: { domain: LinkableDomain }) {
  const entriesQuery = useDomainEntriesQuery(domain)
  const [editing, setEditing] = useState<Transaction | null>(null)

  if (entriesQuery.isPending) {
    return (
      <PageSection title="Connected services" className="col-span-12">
        <Skeleton className="bg-secondary h-44 w-full" />
      </PageSection>
    )
  }
  if (entriesQuery.isError) {
    return (
      <PageSection title="Connected services" className="col-span-12">
        <InlineError>
          Could not load tagged finance entries ({entriesQuery.error.message}).
        </InlineError>
      </PageSection>
    )
  }
  const entries = entriesQuery.data ?? []
  if (entries.length === 0) return null

  return (
    <PageSection title="Connected services" className="col-span-12">
      <div className="button-card-grid">
        {entries.map((row) => (
          <Card
            key={row.id}
            title={row.title}
            lines={[
              `${formatDayMonth(row.at.slice(0, 10))} • ${TYPE_LABEL[row.type]}${
                row.kind ? ` • ${kindLabel(row)}` : ''
              }${row.status === 'expected' ? ' • Expected' : ''}`,
            ]}
            style={row.status === 'expected' ? { opacity: 0.5 } : undefined}
            footer={
              row.closes_month === null ? (
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    className="action-edit"
                    aria-label={`Edit ${row.title}`}
                    title="Edit"
                    onClick={() => setEditing(row)}
                  >
                    <Pencil />
                  </Button>
                </div>
              ) : undefined
            }
          >
            <p className="text-gold-text font-semibold tabular-nums">{money(row.amount)}</p>
            {row.notes && <p className="text-text-muted line-clamp-2 text-sm">{row.notes}</p>}
            {row.monthly_id && (
              <p className="text-text-muted text-xs">
                This month only — the {row.cadence ?? 'monthly'} item stays.
              </p>
            )}
          </Card>
        ))}
      </div>
      {editing && <TransactionModal transaction={editing} onClose={() => setEditing(null)} />}
    </PageSection>
  )
}
