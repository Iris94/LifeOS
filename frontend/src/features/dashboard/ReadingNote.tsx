import { useState, type ReactNode } from 'react'

import { Button } from '@/components/ui/button'
import { edgeBackground } from '@/components/widgets/facet'
import { stripEmoji } from '@/lib/format'
import { cn } from '@/lib/utils'

/** Longer than this gets clamped behind "Show all". */
const LONG_TEXT = 260

interface ReadingNoteProps {
  avatar: ReactNode
  color: string
  /** Who says it and when. */
  source: string
  title?: string
  text: string
  actions?: ReactNode
}

/**
 * Something to read, not to solve: written like an agent's message in the
 * chat (flat bubble, the speaker's edge), so it never looks like a task or
 * an event.
 */
export function ReadingNote({ avatar, color, source, title, text, actions }: ReadingNoteProps) {
  const [expanded, setExpanded] = useState(false)
  const isLong = text.length > LONG_TEXT
  return (
    <li className="flex gap-3">
      {/* As wide as the date leaf of "Coming up", so both edges line up. */}
      <div className="flex w-14 shrink-0 justify-center self-start pt-1">{avatar}</div>
      <div
        className="bg-bubble rounded-chip min-w-0 flex-1 bg-no-repeat py-3 pr-4 pl-5"
        style={{ backgroundImage: edgeBackground(color) }}
      >
        {title && <h3 className="text-text text-sm font-semibold">{title}</h3>}
        <p className="text-text-muted text-[13px]">{source}</p>
        <p
          className={cn(
            'text-text mt-2 text-sm leading-relaxed whitespace-pre-line',
            isLong && !expanded && 'line-clamp-4',
          )}
        >
          {stripEmoji(text)}
        </p>
        {(isLong || actions) && (
          <div className="mt-1 -ml-4 flex flex-wrap">
            {isLong && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                aria-expanded={expanded}
                onClick={() => setExpanded((value) => !value)}
              >
                {expanded ? 'Show less' : 'Show all'}
              </Button>
            )}
            {actions}
          </div>
        )}
      </div>
    </li>
  )
}
