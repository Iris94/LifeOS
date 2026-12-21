import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

interface TabsProps<T extends string> {
  options: readonly { value: T; label: string }[]
  value: T
  onChange: (value: T) => void
  ariaLabel: string
  className?: string
}

/** Switches between views of one section: plain buttons next to each
 * other, as wide as their text. Never stretched over the full width. */
export function Tabs<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
  className,
}: TabsProps<T>) {
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={cn('mb-4 flex flex-wrap gap-1', className)}
    >
      {options.map((option) => (
        <Button
          key={option.value}
          type="button"
          role="tab"
          aria-selected={value === option.value}
          size="chip"
          className="max-laptop:px-2"
          variant={value === option.value ? 'selected' : 'ghost'}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </Button>
      ))}
    </div>
  )
}
