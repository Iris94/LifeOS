import { Chart } from '@/components/charts/Chart'
import { SliceList } from '@/components/charts/SliceList'
import { paintGroups } from '@/components/charts/groups'
import { agentColorValue } from '@/components/agent/agentAppearance'
import { useAgentsQuery } from '@/features/settings/api'
import type { Slice } from '@/components/charts/types'
import {
  expenseGroups,
  incomeGroups,
  money,
  overviewSlices,
  savingsSlices,
  sumAmounts,
  type SliceGroup,
} from './display'
import type { FinanceOverview } from './schemas'

/** `overview` sits next to the cash flow; the others are tabs below. */
export type MonthTab = 'overview' | 'income' | 'expenses' | 'savings'

interface BreakdownProps {
  label: string
  centerLabel: string
  centerValue: string
  emptyText: string
  /** Either one list, or several that together make the whole. */
  slices?: Slice[]
  groups?: SliceGroup[]
  note?: string
}

/** A donut with its amounts next to it. Groups take as many columns as fit,
 * so a new group (a linked domain) needs no new layout. */
function Breakdown({
  label,
  centerLabel,
  centerValue,
  emptyText,
  groups: rawGroups,
  slices: ownSlices,
  note,
}: BreakdownProps) {
  const ranked = rawGroups ? paintGroups(rawGroups) : undefined
  const groups = ranked?.groups
  const slices = ranked?.donut ?? ownSlices ?? []
  if (slices.length === 0) return <p className="text-text-muted text-sm">{emptyText}</p>
  const total = slices.reduce((value, slice) => value + slice.value, 0)
  return (
    <div className="flex flex-col items-center gap-8 laptop:min-h-72 laptop:flex-row laptop:gap-6 desktop:min-h-80 desktop:gap-12">
      <Chart
        type="donut"
        label={label}
        slices={slices}
        centerLabel={centerLabel}
        centerValue={centerValue}
        formatValue={money}
      />
      <div className="flex w-full min-w-0 flex-1 flex-col gap-5">
        {groups ? (
          // Columns, not a grid: a short list never leaves a hole under it.
          <div className="-mb-6 [columns:17rem_3] gap-x-10">
            {groups.map((group) => (
              <div key={group.title} className="break-inside-avoid pb-6">
                <SliceList {...group} total={total} formatValue={money} />
              </div>
            ))}
          </div>
        ) : (
          <div className="max-w-2xl">
            <SliceList slices={slices} total={total} formatValue={money} />
          </div>
        )}
        {note && <p className="text-text-muted text-sm">{note}</p>}
      </div>
    </div>
  )
}

function availableText({ facts }: FinanceOverview): string {
  if (facts.available >= 0) {
    return `You have ${money(facts.in_hand)} in hand this month. Agents plan only with what is available.`
  }
  const missing = money(-facts.available)
  return facts.expected_income > 0
    ? `${missing} of what is reserved or spent is waiting for expected income.`
    : `This month needs ${missing} more than came in. Savings cover it.`
}

/** The current month as charts; every view reads the same overview. */
export function MonthCharts({ tab, overview }: { tab: MonthTab; overview: FinanceOverview }) {
  const { facts } = overview
  const agents = useAgentsQuery().data
  // A domain list wears its agent's colour (Kinetix, Apex, …) when set.
  const domainHue = (domain: string) =>
    agentColorValue(agents?.find((agent) => agent.domain === domain)?.color_key)
  if (tab === 'income') {
    return (
      <Breakdown
        groups={incomeGroups(overview, domainHue)}
        label="Income this month"
        centerLabel="Received"
        centerValue={money(facts.received)}
        emptyText="No income yet this month."
        note={
          facts.expected_income > 0
            ? `${money(facts.expected_income)} is still expected.`
            : undefined
        }
      />
    )
  }
  if (tab === 'savings') {
    const planned = sumAmounts(overview.savings_planned)
    return (
      <Breakdown
        slices={savingsSlices(overview)}
        label="Savings"
        centerLabel={planned > 0 ? "With this month's plan" : 'Saved so far'}
        centerValue={money(overview.savings_total + planned)}
        emptyText={
          overview.savings_total < 0
            ? `Earlier months cost ${money(-overview.savings_total)} more than they brought in.`
            : 'Nothing saved yet. What is left of a month lands here when the month ends.'
        }
      />
    )
  }
  if (tab === 'expenses') {
    return (
      <Breakdown
        groups={expenseGroups(overview, domainHue)}
        label="Expenses this month"
        centerLabel="Spent"
        centerValue={money(facts.spent)}
        emptyText="Nothing spent yet this month."
        note={facts.reserved > 0 ? `${money(facts.reserved)} is still to be paid.` : undefined}
      />
    )
  }
  return (
    <Breakdown
      slices={overviewSlices(overview)}
      label="Where this month's money is"
      centerLabel="Available"
      centerValue={money(Math.max(0, facts.available))}
      emptyText="Nothing here yet this month. Start with Manual entry."
      note={availableText(overview)}
    />
  )
}
