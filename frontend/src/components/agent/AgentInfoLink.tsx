import { useEffect, useState } from 'react'
import { X } from 'lucide-react'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { cn } from '@/lib/utils'
import { AgentAvatar, type AgentAvatarState } from './AgentAvatar'
import { AgentSpeech } from './AgentSpeech'

interface AgentInfoLinkProps {
  title: string
  message: string
  /** Identifies the message: a new id opens the bubble again. */
  messageId?: string | number
  /** Set while an answer is awaited: the bubble opens and shows the loader. */
  pendingId?: number | null
  /** What the loader is waiting for; defaults to "Thinking". */
  pendingLabel?: string
  /** Short clock label shown next to the NEURO chip, e.g. "11:02". */
  timeLabel?: string
  state?: AgentAvatarState
  typewriter?: boolean
  /** Size classes of the avatar. */
  avatarClassName?: string
}

/** How long a fully typed message stays open before it closes by itself. */
const AUTO_CLOSE_MS = 12_000
/** Roughly what fits the three visible lines; longer replies get an expander. */
const CLAMP_LENGTH = 160

/**
 * Neuro: the bare AI core, plus a message bubble to its left.
 * The bubble is absolute, so it grows down over the content and never moves
 * anything. It opens when a message arrives and closes by itself once read
 * (not while hovered, focused or expanded); a click on the core toggles it,
 * and a bubble opened that way stays until it is closed. Renders no wrapper:
 * the parent must be positioned, the bubble is placed against it.
 */
export function AgentInfoLink({
  title,
  message,
  messageId = message,
  pendingId = null,
  pendingLabel,
  timeLabel,
  state = 'idle',
  typewriter = true,
  avatarClassName,
}: AgentInfoLinkProps) {
  const [speaking, setSpeaking] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [hovered, setHovered] = useState(false)
  const [focused, setFocused] = useState(false)
  const [closedId, setClosedId] = useState<string | number | null>(null)
  const [typedId, setTypedId] = useState<string | number | null>(null)
  const [pinnedId, setPinnedId] = useState<string | number | null>(null)

  const pending = pendingId !== null
  const bubbleId = pending ? `pending-${pendingId}` : messageId
  const hasContent = pending || message.length > 0
  const open = hasContent && closedId !== bubbleId
  const typed = typedId === bubbleId
  const isBriefing = title.length > 0 // Only the briefing opens with a greeting.
  const autoClose =
    open && typed && pinnedId !== bubbleId && !expanded && !hovered && !focused

  const close = () => {
    setClosedId(bubbleId)
    setExpanded(false)
    // The bubble unmounts under the pointer, so no leave/blur event follows.
    setHovered(false)
    setFocused(false)
  }

  const toggle = () => {
    if (open) {
      close()
      return
    }
    setClosedId(null)
    setPinnedId(bubbleId)
  }

  useEffect(() => {
    if (!autoClose) return
    const timeout = window.setTimeout(() => setClosedId(bubbleId), AUTO_CLOSE_MS)
    return () => window.clearTimeout(timeout)
  }, [autoClose, bubbleId])

  return (
    <>
      <button
        type="button"
        onClick={toggle}
        disabled={!hasContent}
        aria-expanded={open}
        aria-label={open ? 'Hide Neuro message' : 'Show Neuro message'}
        className="block rounded-full transition-[--accent,--text-muted,filter] duration-200 [--text-muted:var(--core-ring)] enabled:hover:[--accent:var(--gold-hover)] enabled:hover:[--text-muted:var(--text)] enabled:hover:drop-shadow-[0_0_10px_var(--gold)] disabled:cursor-default motion-reduce:transition-none"
      >
        <AgentAvatar state={speaking ? 'speaking' : pending ? 'thinking' : state} className={avatarClassName} />
      </button>

      {open && (
        <GlassPanel
          variant="pop"
          padding="none"
          onPointerEnter={() => setHovered(true)}
          onPointerLeave={() => setHovered(false)}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          className="absolute top-3 right-full mr-3 w-[30rem] animate-in px-4 py-3 duration-200 fade-in slide-in-from-right-2 motion-reduce:animate-none"
        >
          <div className="flex items-center gap-2.5">
            <span className="cut-sm bg-(--gold) px-2.5 py-[3px] font-heading text-[11px] font-semibold tracking-[0.22em] text-(--on-gold)">
              NEURO
            </span>
            {timeLabel && <span className="text-xs text-(--text-muted)">{timeLabel}</span>}
            <button
              type="button"
              onClick={close}
              aria-label="Close Neuro message"
              className="-my-1 -mr-1.5 ml-auto flex size-7 items-center justify-center rounded-md text-(--text-muted) transition-colors duration-150 hover:bg-(--secondary-hover) hover:text-(--text)"
            >
              <X className="size-4" aria-hidden="true" />
            </button>
          </div>

          {pending ? (
            <CoreLoader variant="inline" size={44} label={pendingLabel ?? 'Thinking'} className="mt-2" />
          ) : (
            <>
              <div
                className={cn('mt-2', expanded ? 'max-h-[60dvh] overflow-y-auto' : 'line-clamp-3')}
              >
                <AgentSpeech
                  title={title}
                  message={message}
                  typewriter={typewriter && !typed}
                  onDone={() => setTypedId(bubbleId)}
                  onTypingChange={setSpeaking}
                />
              </div>

              {(isBriefing || message.length > CLAMP_LENGTH) && (
                <button
                  type="button"
                  onClick={() => setExpanded((value) => !value)}
                  aria-expanded={expanded}
                  className="mt-1.5 text-sm text-(--gold-text) transition-colors duration-150 hover:text-(--text) hover:underline hover:decoration-(--underline) hover:decoration-2 hover:underline-offset-[5px]"
                >
                  {expanded ? 'Show less' : isBriefing ? 'Open briefing →' : 'Show all'}
                </button>
              )}
            </>
          )}
        </GlassPanel>
      )}
    </>
  )
}
