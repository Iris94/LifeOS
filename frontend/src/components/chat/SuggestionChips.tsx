import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

interface SuggestionChipsProps {
  items: string[]
  onPick: (text: string) => void
  className?: string
}

export function SuggestionChips({ items, onPick, className }: SuggestionChipsProps) {
  if (items.length === 0) return null

  return (
    <div className={cn('flex flex-wrap items-center justify-center gap-2', className)}>
      {items.map((item) => (
        <Button key={item} type="button" variant="chip" size="chip" onClick={() => onPick(item)}>
          {item}
        </Button>
      ))}
    </div>
  )
}
