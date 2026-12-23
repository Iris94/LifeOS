import type { Slice } from '@/components/charts/types'
import type { CategoryTotal, FinanceOverview, Transaction, TransactionType } from './schemas'

/* How finance data looks: labels, colours and chart slices. The numbers
 * themselves come from the backend. */

export const UNSORTED = 'Other'

export const TYPE_LABEL: Record<TransactionType, string> = {
  income: 'Income',
  expense: 'Expense',
  savings: 'Savings',
}
export const KIND_LABEL: Record<NonNullable<Transaction['kind']>, string> = {
  subscription: 'Subscription',
  recurring: 'Recurring',
  planned: 'Planned',
}
/** The kind, and that it comes once a year when it does. */
export function kindLabel(row: Pick<Transaction, 'kind' | 'cadence'>): string {
  if (!row.kind) return ''
  return row.cadence === 'yearly' ? `${KIND_LABEL[row.kind]}, yearly` : KIND_LABEL[row.kind]
}
export const TYPE_COLOR: Record<TransactionType, string> = {
  income: 'var(--flow-income)',
  expense: 'var(--flow-expense)',
  savings: 'var(--flow-savings)',
}

/** Entries of a group have no colour of their own: the group's hue is on
 * its donut slice and at the title of its list. */
const UNRANKED = 'var(--data-other)'

/** One hue per group (DESIGN_SPEC 5.1). Domains take their agent's colour
 * when it has one (see `domainHue`), else DOMAIN_HUES. */
const GROUP_HUES = {
  categories: 'var(--gold)',
  monthly: 'var(--tag-blue)',
  yearly: 'var(--tag-violet)',
  extraMoney: 'var(--flow-savings)',
  planned: 'var(--gold)',
}
export const DOMAIN_HUES: Record<string, string> = {
  finances: 'var(--tag-blue)',
  body: 'var(--tag-amber)',
  car: 'var(--tag-orange)',
  goals: 'var(--tag-rose)',
  schedule: 'var(--tag-teal)',
  projects: 'var(--tag-petrol)',
}

/** The hue of a domain's list: its agent's colour, if the agent has one. */
export type DomainHue = (domain: string) => string | null

/** One list next to a chart. */
export interface SliceGroup {
  title: string
  hue: string
  slices: Slice[]
  emptyText: string
}

/** Biggest first. */
function categorySlices(totals: CategoryTotal[]): Slice[] {
  return totals
    .map(({ category, amount }) => ({
      key: category,
      label: category,
      value: amount,
      color: UNRANKED,
      tag: category === UNSORTED ? 'not sorted yet' : undefined,
    }))
    .sort((a, b) => b.value - a.value)
}

/** What is already paid first, then the biggest. */
function rowSlices(rows: Transaction[]): Slice[] {
  return rows
    .map((row) => ({
      key: row.id,
      label: row.title,
      value: row.amount,
      color: UNRANKED,
      expected: row.status === 'expected',
      tag: row.status === 'expected' ? 'expected' : undefined,
    }))
    .sort((a, b) => Number(a.expected) - Number(b.expected) || b.value - a.value)
}

export const DOMAIN_LABELS: Record<string, string> = {
  body: 'Body',
  goals: 'Goals',
  car: 'Car',
  schedule: 'Schedule',
  projects: 'Projects',
}

/** Primary domain owns the chart group; extra-only rows (visible in other
 * domains) group under their first extra domain so nothing disappears. */
function groupDomain(row: Transaction): string | undefined {
  return row.domain ?? row.extra_domains[0]
}

/** One group per domain. Its rows are kept out of the other groups, so every
 * amount counts once. */
function domainGroups(rows: Transaction[], domainHue: DomainHue): SliceGroup[] {
  const byDomain = new Map<string, Transaction[]>()
  for (const row of rows) {
    const domain = groupDomain(row)
    if (domain) byDomain.set(domain, [...(byDomain.get(domain) ?? []), row])
  }
  return [...byDomain.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([domain, domainRows]) => ({
      title: DOMAIN_LABELS[domain] ?? domain,
      hue: domainHue(domain) ?? DOMAIN_HUES[domain] ?? 'var(--data-2)',
      slices: rowSlices(domainRows),
      emptyText: 'Nothing here yet.',
    }))
}

/** The month's income or expenses in its main groups, every amount exactly
 * once: one-off money by category, what repeats by name, then the domains. */
export function monthGroups(
  overview: FinanceOverview,
  type: 'income' | 'expense',
  domainHue: DomainHue,
): SliceGroup[] {
  const rows = overview.monthly.filter(
    (row) => row.type === type && row.status !== 'skipped' && !groupDomain(row),
  )
  // A paid planned row is already in the category totals.
  const planned = rows.filter((row) => row.kind === 'planned' && row.status === 'expected')
  const yearly = rows.filter((row) => row.cadence === 'yearly')
  const groups: SliceGroup[] = [
    {
      title: 'Categories',
      hue: GROUP_HUES.categories,
      slices: [
        ...categorySlices(type === 'income' ? overview.income : overview.expenses),
        ...rowSlices(planned),
      ],
      emptyText: type === 'income' ? 'Nothing else this month.' : 'Nothing spent yet this month.',
    },
    {
      title: 'Monthly',
      hue: GROUP_HUES.monthly,
      slices: rowSlices(rows.filter((row) => row.kind !== 'planned' && row.cadence !== 'yearly')),
      emptyText: 'Nothing repeats every month yet.',
    },
  ]
  // Most months have nothing yearly, so the group shows only when it counts.
  if (yearly.length > 0) {
    groups.push({
      title: 'Yearly',
      hue: GROUP_HUES.yearly,
      slices: rowSlices(yearly),
      emptyText: '',
    })
  }
  return [
    ...groups,
    ...domainGroups(
      overview.domain_rows.filter((row) => row.type === type),
      domainHue,
    ),
  ]
}

export function savingsGroups(overview: FinanceOverview, domainHue: DomainHue): SliceGroup[] {
  const planned = overview.savings_planned.filter((row) => !groupDomain(row))
  return [
    {
      title: 'Extra money',
      hue: GROUP_HUES.extraMoney,
      slices: [
        { key: 'extra', label: 'Saved so far', value: overview.savings_total, color: UNRANKED },
      ].filter((slice) => slice.value > 0),
      emptyText: 'Nothing saved yet.',
    },
    {
      title: 'Planned',
      hue: GROUP_HUES.planned,
      slices: rowSlices(planned),
      emptyText: '',
    },
    ...domainGroups(overview.savings_planned, domainHue),
  ].filter((group) => group.title !== 'Planned' || group.slices.length > 0)
}

/** Where this month's money is, always the same four parts. Income that has
 * not arrived is only mentioned under the chart. */
export function overviewSlices({ facts }: FinanceOverview): Slice[] {
  return [
    { key: 'spent', label: 'Spent', value: facts.spent, color: TYPE_COLOR.expense },
    {
      key: 'reserved',
      label: 'Reserved',
      value: facts.reserved,
      color: TYPE_COLOR.expense,
      expected: true,
    },
    { key: 'savings', label: 'Savings', value: facts.set_aside, color: TYPE_COLOR.savings },
    { key: 'left', label: 'Left', value: Math.max(0, facts.available), color: TYPE_COLOR.income },
  ]
}

/** Monthly expenses that count this month, paid or not. */
export function monthlyExpenses(overview: FinanceOverview): Transaction[] {
  return overview.monthly.filter(
    (row) => row.type === 'expense' && row.status !== 'skipped' && row.cadence !== 'yearly',
  )
}

export function sumAmounts(rows: { amount: number }[]): number {
  return rows.reduce((total, row) => total + row.amount, 0)
}

export function money(value: number): string {
  return `${value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} KM`
}

export function monthLabel(month: string): string {
  const [year, index] = month.split('-').map(Number)
  return new Date(year, index - 1, 1).toLocaleDateString('en-US', {
    month: 'long',
    year: 'numeric',
  })
}

export function shiftMonth(month: string, by: number): string {
  const [year, index] = month.split('-').map(Number)
  return new Date(Date.UTC(year, index - 1 + by, 1)).toISOString().slice(0, 7)
}
