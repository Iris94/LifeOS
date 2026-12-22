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
export const TYPE_COLOR: Record<TransactionType, string> = {
  income: 'var(--flow-income)',
  expense: 'var(--flow-expense)',
  savings: 'var(--flow-savings)',
}

/** Slices are painted per group where they are drawn (`paintGroups`), so
 * the donut and its lists agree; this is only the colour before that. */
const UNRANKED = 'var(--data-other)'

/** One hue per list (DESIGN_SPEC 5.1). Domain lists take their agent's
 * colour when it has one (see `domainHue`), else these. */
const GROUP_HUES = {
  categories: 'var(--gold)',
  subscriptions: 'var(--tag-blue)',
  recurring: 'var(--tag-violet)',
  monthlyIncome: 'var(--flow-income)',
  otherIncome: 'var(--gold)',
}
export const DOMAIN_HUES: Record<string, string> = {
  finances: 'var(--tag-blue)',
  body: 'var(--tag-amber)',
  car: 'var(--tag-orange)',
  goals: 'var(--tag-rose)',
  schedule: 'var(--tag-teal)',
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
}

/** Rows tagged with an origin domain, grouped per domain. They are kept
 * out of the category/monthly groups so every amount counts once. */
function domainGroups(
  overview: FinanceOverview,
  type: TransactionType,
  domainHue: DomainHue,
): SliceGroup[] {
  const byDomain = new Map<string, Transaction[]>()
  for (const row of overview.domain_rows ?? []) {
    // Primary domain owns the chart group; extra-only rows (visible in
    // other domains) group under their first extra domain so nothing
    // disappears from the charts.
    const group = row.domain ?? row.extra_domains?.[0]
    if (row.type !== type || !group) continue
    byDomain.set(group, [...(byDomain.get(group) ?? []), row])
  }
  return [...byDomain.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([domain, rows]) => ({
      title: DOMAIN_LABELS[domain] ?? domain,
      hue: domainHue(domain) ?? DOMAIN_HUES[domain] ?? 'var(--data-2)',
      slices: rowSlices(rows),
      emptyText: 'Nothing here yet.',
    }))
}

export function incomeGroups(overview: FinanceOverview, domainHue: DomainHue): SliceGroup[] {
  const monthly = overview.monthly.filter(
    (row) =>
      row.type === 'income' &&
      row.status !== 'skipped' &&
      !row.domain &&
      !(row.extra_domains?.length ?? 0),
  )
  return [
    {
      title: 'Monthly income',
      hue: GROUP_HUES.monthlyIncome,
      slices: rowSlices(monthly),
      emptyText: 'No income repeats yet.',
    },
    {
      title: 'Other income',
      hue: GROUP_HUES.otherIncome,
      slices: categorySlices(overview.income),
      emptyText: 'Nothing else this month.',
    },
    ...domainGroups(overview, 'income', domainHue),
  ]
}

/** Every expense of the month exactly once: one-off ones by category, the
 * monthly ones by name. A linked domain becomes one more group here. */
export function expenseGroups(overview: FinanceOverview, domainHue: DomainHue): SliceGroup[] {
  const monthly = monthlyExpenses(overview).filter(
    (row) => !row.domain && !(row.extra_domains?.length ?? 0),
  )
  const ofKind = (kind: Transaction['kind']) => monthly.filter((row) => row.kind === kind)
  return [
    {
      title: 'Categories',
      hue: GROUP_HUES.categories,
      slices: categorySlices(overview.expenses),
      emptyText: 'Nothing spent yet this month.',
    },
    {
      title: 'Subscriptions',
      hue: GROUP_HUES.subscriptions,
      slices: rowSlices(ofKind('subscription')),
      emptyText: 'No subscriptions this month.',
    },
    {
      title: 'Recurring',
      hue: GROUP_HUES.recurring,
      slices: rowSlices(ofKind('recurring')),
      emptyText: 'Nothing recurring this month.',
    },
    ...domainGroups(overview, 'expense', domainHue),
  ]
}

/** One whole: this month's money, received plus still expected. While the
 * salary is missing, the reserved parts are carved out of it. */
export function overviewSlices({ facts }: FinanceOverview): Slice[] {
  return [
    { key: 'spent', label: 'Spent', value: facts.spent, color: TYPE_COLOR.expense },
    {
      key: 'reserved',
      label: 'Reserved for this month',
      value: facts.reserved,
      color: TYPE_COLOR.expense,
      expected: true,
    },
    {
      key: 'setAside',
      label: 'Set aside for later',
      value: facts.set_aside,
      color: TYPE_COLOR.savings,
      expected: true,
    },
    {
      key: 'available',
      label: 'Available',
      value: Math.max(0, facts.available),
      color: TYPE_COLOR.income,
    },
    {
      key: 'expectedIncome',
      label: 'Expected income, not counted yet',
      value: Math.max(0, facts.expected_income + Math.min(0, facts.available)),
      color: TYPE_COLOR.income,
      expected: true,
    },
  ].filter((slice) => slice.value > 0)
}

export function savingsSlices(overview: FinanceOverview): Slice[] {
  const colors = ['var(--data-1)', 'var(--data-3)', 'var(--data-5)']
  return [
    {
      key: 'extra',
      label: 'Extra money so far',
      value: overview.savings_total,
      color: TYPE_COLOR.savings,
    },
    ...overview.savings_planned.map((row, index) => ({
      key: row.id,
      label: row.title,
      value: row.amount,
      color: colors[index % colors.length],
      expected: true,
      tag: 'planned',
    })),
  ].filter((slice) => slice.value > 0)
}

/** Monthly expenses that count this month, paid or not. */
export function monthlyExpenses(overview: FinanceOverview): Transaction[] {
  return overview.monthly.filter((row) => row.type === 'expense' && row.status !== 'skipped')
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
