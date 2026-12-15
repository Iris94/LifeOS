import type { LucideIcon } from 'lucide-react'
import { TrendingDown, TrendingUp } from 'lucide-react'
import { Skeleton } from '@/components/ui/skeleton'
import { formatMoney, formatNumber, formatOneDecimal } from '@/lib/format'
import { cn } from '@/lib/utils'
import { GlassPanel } from './GlassPanel'
import { ProgressBar, type ProgressTone } from './ProgressBar'
import { Sparkline } from './Sparkline'

type StatTone = 'default' | 'accent' | 'success' | 'danger'

const VALUE_CLASS: Record<StatTone, string> = {
  default: 'text-(--text)',
  accent: 'text-(--accent)',
  success: 'text-(--accent-2)',
  danger: 'text-(--danger)',
}

const VALUE_SIZE = {
  sm: 'text-2xl',
  md: 'text-2xl sm:text-[32px]',
  lg: 'text-[28px] sm:text-4xl',
} as const

interface StatCardProps {
  label: string
  value: string | number
  unit?: string
  format?: 'money' | 'number' | 'percent' | 'none'
  icon?: LucideIcon
  delta?: { value: number; direction: 'up' | 'down'; positiveIsGood?: boolean; label?: string }
  hint?: string
  trend?: number[]
  progress?: { value: number; max: number; label?: string }
  tone?: StatTone
  size?: 'sm' | 'md' | 'lg'
  href?: string
  loading?: boolean
  className?: string
}

function formatValue(value: StatCardProps['value'], format: StatCardProps['format']): string {
  if (format === 'money') return formatMoney(Number(value))
  if (format === 'number') return formatNumber(Number(value))
  if (format === 'percent') return `${formatOneDecimal(Number(value))}%`
  return String(value)
}

export function StatCard({
  label,
  value,
  unit,
  format = 'none',
  icon: Icon,
  delta,
  hint,
  trend,
  progress,
  tone = 'default',
  size = 'md',
  href,
  loading = false,
  className,
}: StatCardProps) {
  if (loading) {
    return (
      <GlassPanel className={cn('h-full', className)} aria-busy="true">
        <Skeleton className="h-4 w-20 bg-(--glass-bg)" />
        <Skeleton className="mt-3 h-9 w-32 bg-(--glass-bg)" />
        <Skeleton className="mt-3 h-3 w-40 bg-(--glass-bg)" />
      </GlassPanel>
    )
  }

  const positiveIsGood = delta?.positiveIsGood ?? true
  const deltaIsGood = delta ? (delta.direction === 'up' ? positiveIsGood : !positiveIsGood) : false
  const DeltaIcon = delta?.direction === 'down' ? TrendingDown : TrendingUp
  const sparklineTone: ProgressTone = tone === 'default' ? 'success' : tone

  const content = (
    <>
      <div className="flex items-start justify-between gap-3">
        <span className="text-[13px] font-medium tracking-wide text-(--text-subtle) uppercase">
          {label}
        </span>
        {Icon && (
          <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] border border-(--glass-border) bg-(--glass-bg) text-(--accent-2)">
            <Icon className="size-4.5" aria-hidden="true" />
          </span>
        )}
      </div>

      <div className="mt-2 flex items-end justify-between gap-3">
        <p className={cn('leading-none font-bold', VALUE_SIZE[size], VALUE_CLASS[tone])}>
          {formatValue(value, format)}
          {unit && format !== 'money' && (
            <span className="ml-1.5 text-base font-medium text-(--text-muted)">{unit}</span>
          )}
        </p>
        {trend && trend.length > 1 && (
          <Sparkline data={trend} tone={sparklineTone} className="w-20 shrink-0 sm:w-28" />
        )}
      </div>

      {(delta || hint) && (
        <div className="mt-2.5 flex flex-wrap items-center gap-2">
          {delta && (
            <span
              className={cn(
                'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[13px] font-medium',
                deltaIsGood ? 'text-(--accent-2)' : 'text-(--danger)',
              )}
            >
              <DeltaIcon className="size-3.5" aria-hidden="true" />
              {formatOneDecimal(delta.value)}
              {delta.label && (
                <span className="font-normal text-(--text-faint)">{delta.label}</span>
              )}
            </span>
          )}
          {hint && <span className="text-[13px] text-(--text-faint)">{hint}</span>}
        </div>
      )}

      {progress && (
        <ProgressBar
          value={progress.value}
          max={progress.max}
          label={progress.label}
          showValue
          tone={tone === 'danger' ? 'danger' : tone === 'success' ? 'success' : 'default'}
          className="mt-4"
        />
      )}
    </>
  )

  if (href) {
    return (
      <a href={href} className="block h-full">
        <GlassPanel className={cn('h-full transition-colors hover:border-(--accent)', className)}>
          {content}
        </GlassPanel>
      </a>
    )
  }

  return <GlassPanel className={cn('h-full', className)}>{content}</GlassPanel>
}
