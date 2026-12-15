import { useMemo } from 'react'
import { Line, LineChart, ResponsiveContainer } from 'recharts'
import { useReducedMotion } from '@/hooks/useReducedMotion'
import type { ProgressTone } from './ProgressBar'

const TONE_STROKE: Record<ProgressTone, string> = {
  default: 'var(--accent-2)',
  accent: 'var(--accent)',
  success: 'var(--accent-2)',
  danger: 'var(--danger)',
}

interface SparklineProps {
  data: number[]
  tone?: ProgressTone
  height?: number
  className?: string
}

export function Sparkline({ data, tone = 'success', height = 56, className }: SparklineProps) {
  const reducedMotion = useReducedMotion()

  const chartData = useMemo(() => data.map((value, index) => ({ index, value })), [data])

  const trendLabel = useMemo(() => {
    if (data.length < 2) return 'Sparkline'
    const first = data[0]
    const last = data[data.length - 1]
    const direction = last > first ? 'Rising' : last < first ? 'Falling' : 'Flat'
    return `${direction} trend over ${data.length} points`
  }, [data])

  if (data.length < 2) {
    return <div className={className} style={{ height }} aria-hidden="true" />
  }

  return (
    <div role="img" aria-label={trendLabel} className={className} style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={chartData} margin={{ top: 4, right: 2, bottom: 4, left: 2 }}>
          <Line
            type="monotone"
            dataKey="value"
            stroke={TONE_STROKE[tone]}
            strokeWidth={2}
            dot={false}
            isAnimationActive={!reducedMotion}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
