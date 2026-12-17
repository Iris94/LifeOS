import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { TRANSACTION_TYPES } from './constants'
import type { DayPoint, GroupPoint } from './schemas'

/** Lazy-loaded with the finances route chunk (same pattern as body progress). */

function moneyFormatter(value: unknown, name: unknown): [string, string] {
  return [`${Number(value ?? 0).toFixed(2)} BAM`, String(name)]
}

function dayLabelFormatter(label: unknown): string {
  return formatDay(String(label))
}

function formatDay(iso: string): string {
  const [year, month, day] = iso.split('-').map(Number)
  return new Date(year, month - 1, day).toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'short',
  })
}

export function ExpenseTrendChart({ points }: { points: DayPoint[] }) {
  return (
    <div>
      <div className="h-56 w-full" role="img" aria-label="Expenses over time">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--rule)" vertical={false} />
            <XAxis
              dataKey="date"
              tickFormatter={formatDay}
              tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
              axisLine={{ stroke: 'var(--edge)' }}
              tickLine={false}
              minTickGap={24}
            />
            <YAxis
              tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              width={44}
            />
            <Tooltip
              formatter={moneyFormatter}
              labelFormatter={dayLabelFormatter}
              contentStyle={{
                background: 'var(--surface-pop)',
                border: '1px solid var(--edge)',
                borderRadius: 10,
                color: 'var(--text)',
                fontSize: 12,
              }}
            />
            <Area
              type="monotone"
              dataKey="expenses"
              name="Expense"
              stroke="#c25b4e"
              fill="#c25b4e"
              fillOpacity={0.18}
              strokeWidth={2}
            />
            <Area
              type="monotone"
              dataKey="income"
              name="Income"
              stroke="#5e9c67"
              fill="#5e9c67"
              fillOpacity={0.15}
              strokeWidth={2}
            />
            <Area
              type="monotone"
              dataKey="atm"
              name="Withdrawal"
              stroke="#4e7fb8"
              fill="#4e7fb8"
              fillOpacity={0.15}
              strokeWidth={2}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1" aria-label="Legend">
        {TRANSACTION_TYPES.map((type) => (
          <span key={type.value} className="text-text-muted flex items-center gap-1.5 text-xs">
            <span
              className="size-2.5 rounded-full"
              style={{ backgroundColor: type.color }}
              aria-hidden="true"
            />
            {type.label}
          </span>
        ))}
      </div>
    </div>
  )
}

export function GroupBarsChart({ points }: { points: GroupPoint[] }) {
  const data = points.map((point) => ({
    ...point,
    label: point.label[0].toUpperCase() + point.label.slice(1),
  }))
  return (
    <div className="h-56 w-full" role="img" aria-label="Spending by group">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--rule)" vertical={false} />
          <XAxis
            dataKey="label"
            tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
            axisLine={{ stroke: 'var(--edge)' }}
            tickLine={false}
            interval={0}
          />
          <YAxis
            tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            width={44}
          />
          <Tooltip
            formatter={(value: unknown) => [`${Number(value ?? 0).toFixed(2)} BAM`, 'Spent']}
            contentStyle={{
              background: 'var(--surface-pop)',
              border: '1px solid var(--edge)',
              borderRadius: 10,
              color: 'var(--text)',
              fontSize: 12,
            }}
          />
          <Bar dataKey="value" fill="var(--gold)" radius={[4, 4, 0, 0]} maxBarSize={56} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
