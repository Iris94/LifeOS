import type { ButtonHTMLAttributes } from 'react'
import { cn } from '@/lib/utils'

type CardButtonProps = ButtonHTMLAttributes<HTMLButtonElement>

/**
 * A whole card as one <button> (for cards that open something): the same
 * surface and radius as Card — the `card` variant tokens of GlassPanel,
 * repeated here because a <button> cannot go through GlassPanel without
 * changing it. Hover and focus use solid tokens only. Interactive
 * elements never nest inside: the card itself is the action.
 */
export function CardButton({ className, children, type = 'button', ...props }: CardButtonProps) {
  return (
    <button
      type={type}
      className={cn(
        'relative flex h-full w-full flex-col rounded-[10px] border border-(--edge) bg-origin-border bg-(image:--surface-card) p-5 text-left shadow-[var(--highlight),var(--shadow-card)] transition-colors hover:border-(--gold) disabled:cursor-not-allowed',
        className,
      )}
      {...props}
    >
      {children}
    </button>
  )
}
