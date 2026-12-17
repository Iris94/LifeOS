import type { ButtonHTMLAttributes } from 'react'
import { Plus, type LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'

interface AddCardButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  /** Shown under the icon; also the button's accessible name by default. */
  title: string
  /** Defaults to Plus: this button always adds something. */
  icon?: LucideIcon
}

/**
 * A card-shaped button for adding: the --surface-add gradient (the card
 * surface spilling into light gold, so it reads as an action at a glance),
 * the icon centred and the title under it. Clicking it opens the add form
 * — in the one Modal — in place of the main layout; there is no separate
 * column label, the title on the card is the label. Same minimum height as
 * CardButton; lay them out with .button-card-grid.
 */
export function AddCardButton({
  title,
  icon: Icon = Plus,
  className,
  type = 'button',
  'aria-label': ariaLabel,
  ...props
}: AddCardButtonProps) {
  return (
    <button
      type={type}
      aria-label={ariaLabel ?? title}
      className={cn(
        'relative flex h-full min-h-44 w-full flex-col items-center justify-center gap-2 rounded-chat border border-edge bg-surface-add bg-origin-border p-5 text-center shadow-raised-card transition-colors hover:border-gold hover:bg-surface-add-hover disabled:cursor-not-allowed',
        className,
      )}
      {...props}
    >
      <Icon aria-hidden="true" className="size-8 text-gold" />
      <span className="text-sm font-semibold text-text">{title}</span>
    </button>
  )
}
