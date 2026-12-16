import { useState } from 'react'
import { cn } from '@/lib/utils'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { AgentAvatar, type AgentAvatarState } from './AgentAvatar'
import { AgentSpeech } from './AgentSpeech'

interface AgentInfoLinkProps {
  title: string
  message: string
  /** Short clock label shown next to the NEURO chip, e.g. "11:02". */
  timeLabel?: string
  state?: AgentAvatarState
  typewriter?: boolean
  onDone?: () => void
  className?: string
}

/**
 * Neuro header dialog box: NEURO chip + time, the briefing message (rendered
 * markdown, clamped to 3 lines with an "Open briefing" expander) and the AI
 * core in its own column separated by the --edge line. The avatar itself is
 * untouched — only this container changed.
 */
export function AgentInfoLink({
  title,
  message,
  timeLabel,
  state = 'idle',
  typewriter,
  onDone,
  className,
}: AgentInfoLinkProps) {
  const [speaking, setSpeaking] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const coreState: AgentAvatarState = speaking ? 'speaking' : state

  return (
    <GlassPanel
      variant="card"
      padding="none"
      className={cn(
        'flex w-full max-w-[600px] overflow-hidden backdrop-blur-md',
        className,
      )}
    >
      <div className="min-w-0 flex-1 px-5 py-3.5 pr-[18px]">
        <div className="flex items-center gap-2.5">
          <span className="cut-sm bg-(--gold) px-2.5 py-[3px] font-heading text-[11px] font-semibold tracking-[0.22em] text-(--on-gold)">
            NEURO
          </span>
          {timeLabel && <span className="text-xs text-(--text-muted)">{timeLabel}</span>}
        </div>

        <div className={cn('mt-2', !expanded && 'line-clamp-3')}>
          <AgentSpeech
            title={title}
            message={message}
            typewriter={typewriter}
            onDone={onDone}
            onTypingChange={setSpeaking}
          />
        </div>

        {message && (
          <button
            type="button"
            onClick={() => setExpanded((value) => !value)}
            aria-expanded={expanded}
            className="mt-1.5 text-sm text-(--gold-text) transition-colors duration-150 hover:text-(--text) hover:underline hover:decoration-(--underline) hover:decoration-2 hover:underline-offset-[5px]"
          >
            {expanded ? 'Show less' : 'Open briefing →'}
          </button>
        )}
      </div>

      <div className="flex w-24 shrink-0 items-center justify-center border-l border-(--edge)">
        <AgentAvatar state={coreState} />
      </div>
    </GlassPanel>
  )
}
