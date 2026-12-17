import type { ButtonHTMLAttributes } from 'react'
import { cn } from '@/lib/utils'

type CardButtonProps = ButtonHTMLAttributes<HTMLButtonElement>

/**
 * A whole card as one <button> (for cards that open something): the same
 * surface and radius as Card — the `card` variant tokens of GlassPanel,
 * repeated here because a <button> cannot go through GlassPanel without
 * changing it — plus the floating shadow, which only clickable cards have.
 * Hover and focus use solid tokens only. Interactive
 * elements never nest inside: the card itself is the action. The minimum
 * height (11rem) is the same for every button card; lay them out with
 * .button-card-grid, and size what is inside in rem.
 */
export function CardButton({ className, children, type = 'button', ...props }: CardButtonProps) {
  return (
    <button
      type={type}
      className={cn(
        'relative flex h-full min-h-44 w-full flex-col rounded-chat border border-edge bg-origin-border bg-surface-card p-5 text-left shadow-raised-card transition-colors hover:border-gold disabled:cursor-not-allowed',
        className,
      )}
      {...props}
    >
      {children}
    </button>
  )
}
