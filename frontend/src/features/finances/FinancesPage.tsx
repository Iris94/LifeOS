import { useState } from 'react'
import { CalendarSync, Link2 } from 'lucide-react'
import { Chart } from '@/components/charts/Chart'
import { Dot } from '@/components/charts/SliceList'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { SegmentedPill } from '@/components/ui/segmented-pill'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs } from '@/components/ui/tabs'
import { AddCardButton } from '@/components/widgets/AddCardButton'
import { CardButton } from '@/components/widgets/CardButton'
import { formatDayMonth } from '@/lib/format'
import { useCashFlowQuery, useLinksQuery, useOverviewQuery, useRepeatMonthlyMutation } from './api'
import { DomainLinksModal } from './DomainLinksModal'
import { money, monthLabel, monthlyExpenses, sumAmounts, TYPE_COLOR } from './display'
import { MonthCharts, type MonthTab } from './MonthCharts'
import { MakeMonthlyModal, MonthlyListModal } from './MonthlyModals'
import type { FinanceOverview, Transaction } from './schemas'
import { TransactionModal } from './TransactionModal'
import { TransactionsSection } from './TransactionsSection'
import { InlineError } from '@/components/feedback/InlineError'

type Period = '7' | '30' | '90'
type ModalState =
  | { view: 'transaction'; transaction?: Transaction }
  | { view: 'monthly'; transaction: Transaction }
  | { view: 'list' }
  | { view: 'links' }
  | null

const PERIODS = [
  { value: '7', label: '7d' },
  { value: '30', label: '30d' },
  { value: '90', label: '90d' },
] as const
const FLOW_SERIES = [
  { key: 'income', label: 'Income', color: TYPE_COLOR.income },
  { key: 'expense', label: 'Expenses', color: TYPE_COLOR.expense },
]
const TABS = [
  { value: 'expenses', label: 'Expenses' },
  { value: 'income', label: 'Income' },
  { value: 'savings', label: 'Savings' },
] as const

function Figure({ label, value, dot }: { label: string; value: string; dot?: string }) {
  return (
    <div>
      <p className="text-text-muted flex items-center gap-2 text-xs">
        {dot && <Dot color={dot} />}
        {label}
      </p>
      <p className="text-text mt-1 text-xl font-semibold whitespace-nowrap">{value}</p>
    </div>
  )
}

function CashFlowSection() {
  const [period, setPeriod] = useState<Period>('30')
  const flow = useCashFlowQuery(period)
  const points = flow.data ?? []
  const income = points.reduce((total, point) => total + point.income, 0)
  const expense = points.reduce((total, point) => total + point.expense, 0)
  return (
    <PageSection
      title="Cash flow"
      className="col-span-12 laptop:col-span-6"
      action={
        <SegmentedPill<Period>
          options={PERIODS}
          value={period}
          onChange={setPeriod}
          ariaLabel="Cash flow period"
          className="w-36"
        />
      }
    >
      {flow.isPending ? (
        <Skeleton className="bg-secondary h-80 w-full" />
      ) : flow.isError ? (
        <InlineError>
          Could not load cash flow ({flow.error.message}).
        </InlineError>
      ) : (
        <>
          <div className="mb-4 flex flex-wrap gap-x-8 gap-y-3">
            <Figure label="Income" value={money(income)} dot={TYPE_COLOR.income} />
            <Figure label="Expenses" value={money(expense)} dot={TYPE_COLOR.expense} />
            <Figure label="Difference" value={money(income - expense)} />
          </div>
          <Chart
            type="area"
            label="Income and expenses by day"
            data={points}
            xKey="date"
            series={FLOW_SERIES}
            formatX={formatDayMonth}
            formatValue={money}
          />
        </>
      )}
    </PageSection>
  )
}

function monthlySummary(overview?: FinanceOverview): string {
  if (!overview) return 'Everything that repeats'
  const expenses = monthlyExpenses(overview)
  const unpaid = expenses.filter((row) => row.status === 'expected')
  if (expenses.length === 0) return 'Nothing repeats yet'
  if (unpaid.length === 0) return 'Nothing left to pay this month'
  return `${unpaid.length} of ${expenses.length} still to pay, ${money(sumAmounts(unpaid))}`
}

/**
 * Finances (docs/FINANCES_SPEC.md): the two button cards, cash flow next to
 * this month's overview, the month's expenses, income and savings in tabs,
 * and the table everything is computed from.
 */
export function FinancesPage() {
  const overviewQuery = useOverviewQuery()
  const overview = overviewQuery.data
  const linksQuery = useLinksQuery()
  const connectedCount = (linksQuery.data ?? []).filter((link) => link.connected).length
  const repeat = useRepeatMonthlyMutation()
  const [tab, setTab] = useState<MonthTab>('expenses')
  const [modal, setModal] = useState<ModalState>(null)
  const closeModal = () => setModal(null)

  return (
    <PageContainer grid>
      <div className="button-card-grid col-span-12">
        <AddCardButton title="Manual entry" onClick={() => setModal({ view: 'transaction' })} />
        <CardButton
          className="items-center justify-center gap-2 text-center"
          onClick={() => setModal({ view: 'list' })}
        >
          <CalendarSync aria-hidden="true" className="text-gold size-8" />
          <span className="text-text text-sm font-semibold">Monthly</span>
          <span className="text-text-muted text-xs">{monthlySummary(overview)}</span>
        </CardButton>
        <CardButton
          className="items-center justify-center gap-2 text-center"
          onClick={() => setModal({ view: 'links' })}
        >
          <Link2 aria-hidden="true" className="text-gold size-8" />
          <span className="text-text text-sm font-semibold">Connected domains</span>
          <span className="text-text-muted text-xs">
            {connectedCount === 0
              ? 'None connected'
              : `${connectedCount} connected — ${linksQuery.data
                  ?.filter((link) => link.connected)
                  .map((link) => link.domain)
                  .join(', ')}`}
          </span>
        </CardButton>
      </div>

      <hr className="rule-fade col-span-12" />

      <CashFlowSection />

      <PageSection
        title="Overview"
        className="col-span-12 laptop:col-span-6"
        action={
          overview && (
            <span className="text-text-muted text-sm">{monthLabel(overview.month)}</span>
          )
        }
      >
        {overviewQuery.isPending ? (
          <Skeleton className="bg-secondary h-80 w-full" />
        ) : !overview ? (
          <InlineError>
            Could not load this month ({overviewQuery.error?.message}).
          </InlineError>
        ) : (
          <MonthCharts tab="overview" overview={overview} />
        )}
      </PageSection>

      {overview && (
        <>
          <hr className="rule-fade col-span-12" />

          <PageSection title={monthLabel(overview.month)} className="col-span-12">
            <Tabs<MonthTab> options={TABS} value={tab} onChange={setTab} ariaLabel="Month view" />
            <MonthCharts tab={tab} overview={overview} />
          </PageSection>

          <hr className="rule-fade col-span-12" />

          {repeat.error && (
            <InlineError className="col-span-12">
              Could not add it to monthly ({repeat.error.message}).
            </InlineError>
          )}
          <TransactionsSection
            // A new month moves the table to it.
            key={overview.month}
            currentMonth={overview.month}
            onEdit={(transaction) => setModal({ view: 'transaction', transaction })}
            onMonthly={(transaction) =>
              // Monthly income starts as a subscription, so there is nothing to ask.
              transaction.type === 'income'
                ? repeat.mutate({ id: transaction.id, kind: 'subscription' })
                : setModal({ view: 'monthly', transaction })
            }
          />
        </>
      )}

      {modal?.view === 'transaction' && (
        <TransactionModal transaction={modal.transaction} onClose={closeModal} />
      )}
      {modal?.view === 'monthly' && overview && (
        <MakeMonthlyModal
          transaction={modal.transaction}
          currentMonth={overview.month}
          onClose={closeModal}
        />
      )}
      {modal?.view === 'list' && overview && (
        <MonthlyListModal
          rows={overview.monthly}
          currentMonth={overview.month}
          onClose={closeModal}
        />
      )}
      {modal?.view === 'links' && <DomainLinksModal onClose={closeModal} />}
    </PageContainer>
  )
}
