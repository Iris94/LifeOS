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

/** Colour belongs to the category, not to its rank, and the order is the
 * validated slot order. A category without a colour stays grey; its name
 * and amount are in the list. */
const EXPENSE_COLORS: Record<string, string> = {
  'Home & Bills': 'var(--chart-1)',
  Groceries: 'var(--chart-2)',
  'Food & Drinks': 'var(--chart-3)',
  Fuel: 'var(--chart-4)',
}
const INCOME_COLORS: Record<string, string> = {
  Salary: 'var(--flow-income)',
  'Side hustle': 'var(--chart-3)',
  Loan: 'var(--chart-4)',
}
const OTHER_COLOR = 'var(--chart-other)'

/** One list next to a chart. */
export interface SliceGroup {
  title: string
  slices: Slice[]
  emptyText: string
}

function categorySlices(totals: CategoryTotal[], colors: Record<string, string>): Slice[] {
  const order = Object.keys(colors)
  const rank = (name: string) => (name in colors ? order.indexOf(name) : order.length)
  return totals
    .map(({ category, amount }) => ({
      key: category,
      label: category,
      value: amount,
      color: colors[category] ?? OTHER_COLOR,
      tag: category === UNSORTED ? 'not sorted yet' : undefined,
    }))
    .sort((a, b) => rank(a.label) - rank(b.label))
}

/** What is already paid first, then the biggest. */
function rowSlices(rows: Transaction[], color: (row: Transaction) => string): Slice[] {
  return rows
    .map((row) => ({
      key: row.id,
      label: row.title,
      value: row.amount,
      color: color(row),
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

const DOMAIN_COLORS: Record<string, string> = {
  body: 'var(--chart-3)',
  goals: 'var(--chart-4)',
  car: 'var(--chart-1)',
  schedule: 'var(--chart-6)',
}

/** Rows tagged with an origin domain, grouped per domain. They are kept
 * out of the category/monthly groups so every amount counts once. */
function domainGroups(overview: FinanceOverview, type: TransactionType): SliceGroup[] {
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
      slices: rowSlices(rows, () => DOMAIN_COLORS[domain] ?? OTHER_COLOR),
      emptyText: 'Nothing here yet.',
    }))
}

export function incomeGroups(overview: FinanceOverview): SliceGroup[] {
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
      slices: rowSlices(monthly, (row) => INCOME_COLORS[row.category] ?? OTHER_COLOR),
      emptyText: 'No income repeats yet.',
    },
    {
      title: 'Other income',
      slices: categorySlices(overview.income, INCOME_COLORS),
      emptyText: 'Nothing else this month.',
    },
    ...domainGroups(overview, 'income'),
  ]
}

/** Every expense of the month exactly once: one-off ones by category, the
 * monthly ones by name. A linked domain becomes one more group here. */
export function expenseGroups(overview: FinanceOverview): SliceGroup[] {
  const monthly = monthlyExpenses(overview).filter(
    (row) => !row.domain && !(row.extra_domains?.length ?? 0),
  )
  const ofKind = (kind: Transaction['kind']) => monthly.filter((row) => row.kind === kind)
  return [
    {
      title: 'Categories',
      slices: categorySlices(overview.expenses, EXPENSE_COLORS),
      emptyText: 'Nothing spent yet this month.',
    },
    {
      title: 'Subscriptions',
      slices: rowSlices(ofKind('subscription'), () => 'var(--chart-5)'),
      emptyText: 'No subscriptions this month.',
    },
    {
      title: 'Recurring',
      slices: rowSlices(ofKind('recurring'), () => 'var(--chart-6)'),
      emptyText: 'Nothing recurring this month.',
    },
    ...domainGroups(overview, 'expense'),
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
  const colors = ['var(--chart-3)', 'var(--chart-4)', 'var(--chart-5)']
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
