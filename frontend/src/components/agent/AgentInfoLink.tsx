import { useCallback, useEffect, useState } from 'react'
import { X } from 'lucide-react'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { stopSpeaking } from '@/lib/speech'
import { cn } from '@/lib/utils'
import { AgentAvatar, type AgentAvatarState } from './AgentAvatar'
import { AgentSpeech } from './AgentSpeech'

interface AgentInfoLinkProps {
  title: string
  message: string
  /** Identifies the message: a new id opens the bubble again. */
  messageId?: string | number
  /**
   * When set, closing the bubble is remembered in localStorage under this
   * key, so the same message does not reopen on the next load (a tap on
   * the core still reopens it manually). Used for the daily briefing,
   * whose message id stays stable across reloads.
   */
  dismissStorageKey?: string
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
  /** When set, clicking the avatar does this instead of toggling the bubble. */
  onAvatarClick?: () => void
  /** When set, the bubble offers to read the message aloud. */
  onPlay?: () => void
  /** When set, the bubble offers a voice-chat button (mobile header). */
  onVoiceChat?: () => void
}

/** How long a fully typed message stays open before it closes by itself. */
const AUTO_CLOSE_MS = 12_000
/** Roughly what fits the three visible lines; longer replies get an expander. */
const CLAMP_LENGTH = 160

function readDismissed(key: string): boolean {
  try {
    return window.localStorage.getItem(key) === '1'
  } catch {
    return false
  }
}

function writeDismissed(key: string, dismissed: boolean) {
  try {
    if (dismissed) window.localStorage.setItem(key, '1')
    else window.localStorage.removeItem(key)
  } catch {
    // Storage unavailable: dismissal just is not remembered.
  }
}

/**
 * Neuro: the bare AI core, plus a message bubble beside it (to its left
 * from laptop up, full-width below the header on phones).
 * The bubble overlays the content and never moves anything. It opens when
 * a message arrives and closes by itself once read
 * (not while hovered or focused; expanded state is per message and resets
 * when a new one arrives); a click on the core toggles it, and a bubble
 * opened that way stays until it is closed. Closing by any path stops
 * the spoken voice with it, and with `dismissStorageKey` the dismissal
 * is remembered across loads. Renders no wrapper:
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
  onAvatarClick,
  onPlay,
  onVoiceChat,
  dismissStorageKey,
}: AgentInfoLinkProps) {
  const pending = pendingId !== null
  const bubbleId = pending ? `pending-${pendingId}` : messageId

  const [speaking, setSpeaking] = useState(false)
  const [hovered, setHovered] = useState(false)
  const [focused, setFocused] = useState(false)
  // A persisted dismissal for this message starts the bubble closed;
  // the core tap (toggle) still reopens it manually.
  const [closedId, setClosedId] = useState<string | number | null>(() =>
    dismissStorageKey && readDismissed(dismissStorageKey) ? bubbleId : null,
  )
  const [typedId, setTypedId] = useState<string | number | null>(null)
  const [pinnedId, setPinnedId] = useState<string | number | null>(null)
  // Expanded is keyed by message id, like pinned: a new message always
  // starts collapsed instead of inheriting the previous one's state.
  const [expandedId, setExpandedId] = useState<string | number | null>(null)

  const hasContent = pending || message.length > 0
  const open = hasContent && closedId !== bubbleId
  const typed = typedId === bubbleId
  const expanded = expandedId === bubbleId
  const isBriefing = title.length > 0 // Only the briefing opens with a greeting.
  const autoClose = open && typed && pinnedId !== bubbleId && !hovered && !focused

  // The dismissal flag is per (key, message): when the briefing arrives
  // after mount, or a new version supersedes the old one, apply the
  // stored state for the incoming message (state adjustment during
  // render). Skipped while pending, whose bubble id is temporary and
  // must always show the loader.
  const dismissInitKey =
    dismissStorageKey && !pending ? `${dismissStorageKey}|${bubbleId}` : null
  const [appliedDismissKey, setAppliedDismissKey] = useState(dismissInitKey)
  if (dismissInitKey !== appliedDismissKey) {
    setAppliedDismissKey(dismissInitKey)
    if (dismissInitKey && dismissStorageKey && readDismissed(dismissStorageKey)) {
      setClosedId(bubbleId)
    }
  }

  // Closing the bubble always stops the voice with it: the X, the
  // auto-close below and the core toggle all go through here.
  const close = useCallback(() => {
    setClosedId(bubbleId)
    setExpandedId(null)
    setSpeaking(false)
    // The bubble unmounts under the pointer, so no leave/blur event follows.
    setHovered(false)
    setFocused(false)
    if (dismissStorageKey) writeDismissed(dismissStorageKey, true)
    stopSpeaking()
  }, [bubbleId, dismissStorageKey])

  const toggle = () => {
    if (open) {
      close()
      return
    }
    setClosedId(null)
    setPinnedId(bubbleId)
    if (dismissStorageKey) writeDismissed(dismissStorageKey, false)
  }

  useEffect(() => {
    if (!autoClose) return
    const timeout = window.setTimeout(close, AUTO_CLOSE_MS)
    return () => window.clearTimeout(timeout)
  }, [autoClose, close])

  return (
    <>
      <button
        type="button"
        onClick={onAvatarClick ?? toggle}
        disabled={!onAvatarClick && !hasContent}
        aria-expanded={onAvatarClick ? undefined : open}
        aria-label={
          onAvatarClick
            ? 'Open voice chat with Neuro'
            : open
              ? 'Hide Neuro message'
              : 'Show Neuro message'
        }
        className="enabled:hover:drop-shadow-glow block rounded-full transition-[--accent,--text-muted,filter] duration-200 [--text-muted:var(--core-ring)] enabled:hover:[--accent:var(--gold-hover)] enabled:hover:[--text-muted:var(--text)] disabled:cursor-default motion-reduce:transition-none"
      >
        <AgentAvatar
          state={speaking ? 'speaking' : pending ? 'thinking' : state}
          className={avatarClassName}
        />
      </button>

      {open && (
        <GlassPanel
          variant="pop"
          padding="none"
          onPointerEnter={() => setHovered(true)}
          onPointerLeave={() => setHovered(false)}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          className="animate-in fade-in slide-in-from-right-2 laptop:absolute laptop:inset-x-auto laptop:top-3 laptop:right-full laptop:left-auto laptop:mr-3 laptop:w-[min(30rem,calc(100vw-2rem))] fixed inset-x-3 top-20 z-50 px-4 py-3 duration-200 motion-reduce:animate-none"
        >
          <div className="flex items-center gap-2.5">
            <span className="cut-sm bg-gold font-heading text-on-gold px-2.5 py-[3px] text-[11px] font-semibold tracking-[0.22em]">
              NEURO
            </span>
            {timeLabel && <span className="text-text-muted text-xs">{timeLabel}</span>}
            <button
              type="button"
              onClick={close}
              aria-label="Close Neuro message"
              className="text-text-muted hover:bg-secondary-hover hover:text-text -my-1 -mr-1.5 ml-auto flex size-7 items-center justify-center rounded-md transition-colors duration-150"
            >
              <X className="size-4" aria-hidden="true" />
            </button>
          </div>

          {pending ? (
            <CoreLoader
              variant="inline"
              size={44}
              label={pendingLabel ?? 'Thinking'}
              className="mt-2"
            />
          ) : (
            <>
              <div
                className={cn('mt-2', expanded ? 'max-h-[40dvh] overflow-y-auto' : 'line-clamp-3')}
              >
                <AgentSpeech
                  title={title}
                  message={message}
                  typewriter={typewriter && !typed}
                  onDone={() => setTypedId(bubbleId)}
                  onTypingChange={setSpeaking}
                />
              </div>

              {(onPlay || onVoiceChat) && (
                <div className="mt-1.5 flex items-center gap-4">
                  {onPlay && (
                    <button
                      type="button"
                      onClick={onPlay}
                      className="text-gold-text hover:text-text text-sm transition-colors duration-150 hover:underline hover:decoration-2 hover:underline-offset-[5px]"
                    >
                      Play
                    </button>
                  )}
                  {onVoiceChat && (
                    <button
                      type="button"
                      onClick={onVoiceChat}
                      className="text-gold-text hover:text-text text-sm transition-colors duration-150 hover:underline hover:decoration-2 hover:underline-offset-[5px]"
                    >
                      Voice chat
                    </button>
                  )}
                </div>
              )}
              {(isBriefing || message.length > CLAMP_LENGTH) && (
                <button
                  type="button"
                  onClick={() => setExpandedId(expanded ? null : bubbleId)}
                  aria-expanded={expanded}
                  className="text-gold-text hover:text-text hover:decoration-underline mt-1.5 text-sm transition-colors duration-150 hover:underline hover:decoration-2 hover:underline-offset-[5px]"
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
