import { motion } from 'motion/react'
import { AlertCircle, BriefcaseBusiness, CarFront, Footprints, Wallet, Weight } from 'lucide-react'
import { DataTable } from '@/components/data/DataTable'
import type { DataColumnDef } from '@/components/data/types'
import { Skeleton } from '@/components/ui/skeleton'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { SectionHeader } from '@/components/widgets/SectionHeader'
import { StatCard } from '@/components/widgets/StatCard'
import { Timeline } from '@/components/widgets/Timeline'
import { WidgetGrid } from '@/components/widgets/WidgetGrid'
import { EmptyState } from '@/components/widgets/EmptyState'
import { useReducedMotion } from '@/hooks/useReducedMotion'
import { formatDate, formatMoney, formatNumber } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useDashboardSummaryQuery, useTransactionsQuery } from './api'
import type { Transaction } from './schemas'

const TRANSACTION_COLUMNS: DataColumnDef<Transaction>[] = [
  {
    id: 'date',
    accessorKey: 'date',
    header: 'Date',
    meta: { mobile: 'meta' },
    cell: ({ row }) => formatDate(row.original.date),
  },
  {
    id: 'merchant',
    accessorKey: 'merchant',
    header: 'Merchant',
    meta: { mobile: 'title' },
  },
  {
    id: 'category',
    accessorKey: 'category',
    header: 'Category',
    meta: { mobile: 'subtitle' },
  },
  {
    id: 'amount',
    accessorKey: 'amount',
    header: 'Amount',
    meta: { mobile: 'value', align: 'right' },
    cell: ({ row }) => (
      <span
        className={cn(
          'font-semibold whitespace-nowrap',
          row.original.amount >= 0 ? 'text-(--accent-2)' : 'text-(--danger)',
        )}
      >
        {formatMoney(row.original.amount)}
      </span>
    ),
  },
  {
    id: 'source',
    accessorKey: 'source',
    header: 'Source',
    meta: { mobile: 'hidden' },
    cell: ({ row }) => <span className="capitalize">{row.original.source}</span>,
  },
]

export function DashboardPage() {
  const summaryQuery = useDashboardSummaryQuery()
  const transactionsQuery = useTransactionsQuery(5)
  const reducedMotion = useReducedMotion()
  const summary = summaryQuery.data

  const containerVariants = {
    hidden: {},
    show: {
      transition: reducedMotion ? {} : { staggerChildren: 0.04 },
    },
  }
  const itemVariants = {
    hidden: reducedMotion ? {} : { opacity: 0, y: 8 },
    show: { opacity: 1, y: 0 },
  }

  if (summaryQuery.isError) {
    return (
      <EmptyState
        icon={AlertCircle}
        title="Couldn't load the dashboard"
        description="The mock API did not respond. Check that MSW is running (VITE_USE_MOCKS=true) and try again."
        action={{ label: 'Try again', onClick: () => void summaryQuery.refetch() }}
      />
    )
  }

  const loading = summaryQuery.isPending
  const stepsPercent = summary
    ? Math.round((summary.health.steps.value / summary.health.steps.goal) * 100)
    : 0

  return (
    <motion.div variants={containerVariants} initial="hidden" animate="show">
      <WidgetGrid cols={12} gap="md">
        {/* Balance: first on mobile, right-hand wide card on desktop */}
        <motion.div
          variants={itemVariants}
          className="order-1 md:col-span-3 lg:order-2 xl:col-span-7"
        >
          <StatCard
            label="Balance"
            value={summary?.finance.balance ?? 0}
            format="money"
            icon={Wallet}
            size="lg"
            loading={loading}
            trend={summary?.finance.trend30d}
            progress={
              summary
                ? {
                    value: summary.finance.goal.current,
                    max: summary.finance.goal.target,
                    label: summary.finance.goal.name,
                  }
                : undefined
            }
            hint={
              summary
                ? `${formatMoney(summary.finance.monthIn)} in · ${formatMoney(summary.finance.monthOut)} out this month`
                : undefined
            }
          />
        </motion.div>

        {/* Today timeline */}
        <motion.div
          variants={itemVariants}
          className="order-2 md:col-span-3 lg:order-1 xl:col-span-5"
        >
          <GlassPanel as="section" className="h-full" aria-busy={loading || undefined}>
            <SectionHeader title="Today" />
            {loading ? (
              <div className="flex flex-col gap-3">
                {Array.from({ length: 4 }).map((_, index) => (
                  <Skeleton key={index} className="h-5 w-full bg-(--glass-bg)" />
                ))}
              </div>
            ) : (
              <Timeline items={summary?.today ?? []} emptyText="Nothing scheduled today." />
            )}
          </GlassPanel>
        </motion.div>

        {/* Steps */}
        <motion.div variants={itemVariants} className="order-3 md:col-span-3 xl:col-span-3">
          <StatCard
            label="Steps"
            value={summary?.health.steps.value ?? 0}
            format="number"
            unit="steps"
            icon={Footprints}
            loading={loading}
            progress={
              summary
                ? {
                    value: summary.health.steps.value,
                    max: summary.health.steps.goal,
                    label: 'Daily goal',
                  }
                : undefined
            }
            hint={summary ? `${stepsPercent}% of goal` : undefined}
          />
        </motion.div>

        {/* Weight */}
        <motion.div variants={itemVariants} className="order-4 md:col-span-3 xl:col-span-3">
          <StatCard
            label="Weight"
            value={summary?.health.weight.value ?? 0}
            format="number"
            unit={summary?.health.weight.unit ?? 'kg'}
            icon={Weight}
            loading={loading}
            delta={
              summary
                ? {
                    value: Math.abs(summary.health.weight.deltaWeek),
                    direction: summary.health.weight.deltaWeek >= 0 ? 'up' : 'down',
                    positiveIsGood: false,
                    label: 'this week',
                  }
                : undefined
            }
          />
        </motion.div>

        {/* New leads */}
        <motion.div variants={itemVariants} className="order-5 md:col-span-3 xl:col-span-3">
          <StatCard
            label="New leads"
            value={summary?.jobs.newLeads ?? 0}
            format="number"
            icon={BriefcaseBusiness}
            tone="accent"
            loading={loading}
            hint={
              summary
                ? `${formatNumber(summary.jobs.draftsReady)} drafts ready · top score ${formatNumber(summary.jobs.topScore)}`
                : undefined
            }
          />
        </motion.div>

        {/* Car */}
        <motion.div variants={itemVariants} className="order-6 md:col-span-3 xl:col-span-3">
          <StatCard
            label="Car · next service"
            value={summary?.car.nextServiceKm ?? 0}
            format="number"
            unit="km"
            icon={CarFront}
            loading={loading}
            hint={
              summary
                ? `Registration ${formatDate(summary.car.registrationDue)} · fuel ${formatMoney(summary.car.fuelThisMonth)} this month`
                : undefined
            }
          />
        </motion.div>

        {/* Recent transactions */}
        <motion.div variants={itemVariants} className="order-7 md:col-span-6 xl:col-span-12">
          <section aria-label="Recent transactions">
            <SectionHeader
              title="Recent transactions"
              action={{ label: 'View all', href: '/finances' }}
            />
            <DataTable
              columns={TRANSACTION_COLUMNS}
              data={transactionsQuery.data ?? []}
              loading={transactionsQuery.isPending}
              emptyText="No transactions yet."
            />
          </section>
        </motion.div>
      </WidgetGrid>
    </motion.div>
  )
}
