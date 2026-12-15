import { cn } from '@/lib/utils'
import { formatPercent } from '@/lib/format'

export type ProgressTone = 'default' | 'accent' | 'success' | 'danger'

const TONE_CLASS: Record<ProgressTone, string> = {
  default: 'bg-(--accent)',
  accent: 'bg-(--accent)',
  success: 'bg-(--accent-2)',
  danger: 'bg-(--danger)',
}

interface ProgressBarProps {
  value: number
  max: number
  label?: string
  showValue?: boolean
  tone?: ProgressTone
  className?: string
}

export function ProgressBar({
  value,
  max,
  label,
  showValue = false,
  tone = 'default',
  className,
}: ProgressBarProps) {
  const percent = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0

  return (
    <div className={className}>
      {(label || showValue) && (
        <div className="mb-1.5 flex items-baseline justify-between gap-3">
          {label && <span className="text-[13px] text-(--text-subtle)">{label}</span>}
          {showValue && (
            <span className="text-[13px] font-medium text-(--text-muted)">
              {formatPercent(percent)}
            </span>
          )}
        </div>
      )}
      <div
        role="progressbar"
        aria-label={label ?? 'Progress'}
        aria-valuemin={0}
        aria-valuemax={max}
        aria-valuenow={Math.round(value)}
        className="h-1.5 w-full overflow-hidden rounded-full bg-(--glass-track)"
      >
        <div
          className={cn('h-full rounded-full transition-[width] duration-500', TONE_CLASS[tone])}
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  )
}
