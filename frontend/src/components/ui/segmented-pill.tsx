import type { LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'

export interface SegmentedOption<T extends string> {
  value: T
  label: string
  icon?: LucideIcon
}

interface SegmentedPillProps<T extends string> {
  options: readonly SegmentedOption<T>[]
  value: T
  onChange: (value: T) => void
  /** Accessible group name when there is no visible label element. */
  ariaLabel?: string
  ariaLabelledBy?: string
  className?: string
}

/**
 * The one pill: a rounded-full surface with no shadow and NO inner padding.
 * Every segment melts into it and takes an equal share (flex-1 basis-0),
 * never narrower than 20px; the active segment is the flat selected-choice
 * colour (`--selected`: gold at night, graphite with gold text by day —
 * no radius and no chamfer of its own —
 * the pill's overflow clips its corners). The focus outline is pulled
 * inside (offset -2px) so the pill edge does not clip it.
 */
export function SegmentedPill<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
  ariaLabelledBy,
  className,
}: SegmentedPillProps<T>) {
  return (
    <div
      role="group"
      aria-label={ariaLabel}
      aria-labelledby={ariaLabelledBy}
      className={cn(
        'flex gap-0 overflow-hidden rounded-full border border-edge bg-origin-border bg-surface-pop p-0',
        className,
      )}
    >
      {options.map((option) => {
        const pressed = option.value === value
        const Icon = option.icon
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={pressed}
            onClick={() => onChange(option.value)}
            className={cn(
              'flex h-9 min-h-9 min-w-5 flex-1 basis-0 items-center justify-center gap-1.5 rounded-none px-0 text-[13px] font-medium whitespace-nowrap text-text transition-colors select-none hover:bg-secondary-hover focus-visible:outline-offset-[-2px] disabled:cursor-not-allowed [&_svg]:size-4 [&_svg]:shrink-0',
              pressed &&
                'bg-selected text-on-selected hover:bg-selected-hover font-semibold',
            )}
          >
            {Icon && <Icon aria-hidden="true" />}
            {option.label}
          </button>
        )
      })}
    </div>
  )
}
