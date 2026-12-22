import type { ReactNode } from 'react'
import { format } from 'date-fns'

import { edgeBackground } from '@/components/widgets/facet'
import { cn } from '@/lib/utils'

interface OverviewRowProps {
  /** The domain's identity colour, a 3px edge on the left. */
  color: string
  /** What kind of thing this is, by shape: a date leaf, an amount, an avatar. */
  lead: ReactNode
  title: string
  /** Kind and timing in words, under the title. */
  meta: string
  /** The row's three buttons; every row gives them the same width. */
  actions?: ReactNode
}

/** One line of the Overview: a flat row, never a card. */
export function OverviewRow({
  color,
  lead,
  title,
  meta,
  actions,
}: OverviewRowProps) {
  return (
    <li
      className={cn(
        'border-table-line flex flex-col gap-3 border-b bg-no-repeat py-4 pl-4 last:border-b-0 @2xl:flex-row @2xl:items-center',
        actions && '@2xl:min-h-24',
      )}
      style={{ backgroundImage: edgeBackground(color) }}
    >
      <div className="flex min-w-0 flex-1 items-center gap-4">
        <div className="flex w-20 shrink-0 justify-center">{lead}</div>
        <div className="min-w-0 flex-1">
          <h3 className="text-text line-clamp-2 text-sm font-semibold" title={title}>
            {title}
          </h3>
          <p className="text-text-muted mt-0.5 text-[13px]">{meta}</p>
        </div>
      </div>
      {actions && <div className="shrink-0 @2xl:w-84">{actions}</div>}
    </li>
  )
}

/** A date as a calendar leaf: only things with a date wear it. */
export function DateLeaf({ date, color }: { date: Date; color: string }) {
  return (
    <time
      dateTime={format(date, 'yyyy-MM-dd')}
      className="bg-bubble rounded-chip flex w-14 flex-col overflow-hidden text-center"
    >
      <span
        className="text-on-tag py-0.5 text-[11px] leading-tight font-semibold"
        style={{ backgroundColor: color }}
      >
        {format(date, 'MMM')}
      </span>
      <span className="font-heading text-text py-1 text-xl leading-tight font-semibold tabular-nums">
        {format(date, 'd')}
      </span>
    </time>
  )
}

/** An amount or a distance: a number that asks for something. */
export function AmountLead({ value, unit }: { value: number; unit: string }) {
  return (
    <span className="text-gold-text text-center leading-tight">
      <span className="font-heading block text-lg font-semibold tabular-nums">
        {value.toLocaleString('en-US', { maximumFractionDigits: 2 })}
      </span>
      <span className="text-[11px] font-medium">{unit}</span>
    </span>
  )
}
