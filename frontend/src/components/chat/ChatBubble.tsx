import type { ReactNode } from 'react'

import { identityText } from '@/components/widgets/facet'
import { cn } from '@/lib/utils'

/**
 * One message of a conversation, the same in the chat and in the voice layer
 * (docs/DESIGN_PATTERNS.md 8). Without `speaker` it is the user's own.
 */
export function ChatBubble({
  id,
  speaker,
  className,
  children,
}: {
  id?: string
  speaker?: { slug: string; name: string; color?: string }
  className?: string
  children: ReactNode
}) {
  const isNeuro = speaker?.slug === 'neuro'
  return (
    <div
      id={id}
      className={cn(
        // shrink-0: this bubble is a flex item in the thread's scroll
        // column; without it a tall bubble gets squeezed to the
        // remaining viewport height and its text clips at the bottom.
        'shrink-0 px-4 py-3 text-sm leading-relaxed whitespace-pre-line',
        speaker
          ? 'bg-bubble text-text rounded-r-chat self-start border-l-[3px]'
          : 'bg-bubble-user text-on-bubble-user rounded-chat self-end',
        className,
      )}
      style={
        speaker && {
          borderLeftColor: isNeuro ? 'var(--gold)' : (speaker.color ?? 'var(--btn-2)'),
        }
      }
    >
      {speaker && (
        <span
          className={cn('mb-1 block text-[11px] font-semibold', isNeuro && 'text-gold-text')}
          style={!isNeuro && speaker.color ? { color: identityText(speaker.color) } : undefined}
        >
          {speaker.name}
        </span>
      )}
      {children}
    </div>
  )
}
