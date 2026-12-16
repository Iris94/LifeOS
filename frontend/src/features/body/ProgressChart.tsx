import { useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { formatDayMonth } from '@/lib/format'
import type { ProgressPoint } from './schemas'

interface ProgressChartProps {
  points: ProgressPoint[]
  unit: string
}

/**
 * The progress line (recharts, lazy-loaded by ProgressPanel so it only
 * ships on /body). Empty weeks stay empty: nulls break the line instead of
 * dropping to zero.
 */
export default function ProgressChart({ points, unit }: ProgressChartProps) {
  const [reducedMotion] = useState(
    () =>
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  )

  return (
    <div className="h-64 w-full" aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
          <CartesianGrid stroke="var(--track)" vertical={false} />
          <XAxis
            dataKey="week_start"
            tickFormatter={(value: string) => formatDayMonth(value)}
            tick={{ fill: 'var(--text-muted)', fontSize: 12 }}
            axisLine={{ stroke: 'var(--edge)' }}
            tickLine={false}
          />
          <YAxis
            domain={[0, 'auto']}
            allowDecimals={false}
            width={48}
            tick={{ fill: 'var(--text-muted)', fontSize: 12 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            formatter={(value: unknown) => [`${String(value)} ${unit}`, unit]}
            labelFormatter={(label: unknown) => `Week of ${formatDayMonth(String(label))}`}
            contentStyle={{
              background: 'var(--surface-pop)',
              border: '1px solid var(--edge)',
              borderRadius: 10,
              color: 'var(--text)',
              fontSize: 13,
            }}
            cursor={{ stroke: 'var(--track)' }}
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke="var(--gold)"
            strokeWidth={2}
            dot={{ r: 3, fill: 'var(--gold)' }}
            activeDot={{ r: 5 }}
            connectNulls={false}
            isAnimationActive={!reducedMotion}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
