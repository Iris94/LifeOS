import { useState } from 'react'
import { cn } from '@/lib/utils'
import { AgentAvatar, type AgentAvatarState } from './AgentAvatar'
import { AgentSpeech } from './AgentSpeech'

interface AgentInfoLinkProps {
  title: string
  message: string
  state?: AgentAvatarState
  typewriter?: boolean
  onDone?: () => void
  className?: string
}

/**
 * Unified InfoLink incoming-call HUD: one rounded panel wrapper holding the
 * briefing transcript with Neuro's geometric AI core floated to the right.
 * Text wraps around the core and its name caption, then continues full
 * width underneath once it passes them. The outer 1px layer in accent at
 * 30% renders as the frame border around the firm inner surface.
 */
export function AgentInfoLink({
  title,
  message,
  state = 'idle',
  typewriter,
  onDone,
  className,
}: AgentInfoLinkProps) {
  const [speaking, setSpeaking] = useState(false)
  const coreState: AgentAvatarState = speaking ? 'speaking' : state

  return (
    <div
      className={cn(
        'w-full max-w-[680px] rounded-(--radius-panel) bg-(--accent)/30 p-px',
        className,
      )}
    >
      <div className="flow-root rounded-(--radius-panel) bg-(--surface-firm) px-5 py-4 backdrop-blur-md">
        {/* AI core + name, floated so the transcript wraps around it */}
        <div className="float-right mb-2 ml-4 flex w-[92px] flex-col items-center gap-1">
          <AgentAvatar state={coreState} />
          <p className="text-sm font-semibold text-(--text)">Neuro</p>
        </div>

        <AgentSpeech
          className="min-w-0"
          title={title}
          message={message}
          typewriter={typewriter}
          onDone={onDone}
          onTypingChange={setSpeaking}
        />
      </div>
    </div>
  )
}
