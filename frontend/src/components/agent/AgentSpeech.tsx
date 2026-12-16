import { useCallback, useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { useReducedMotion } from '@/hooks/useReducedMotion'
import { stripEmoji } from '@/lib/format'
import { cn } from '@/lib/utils'

interface AgentSpeechProps {
  title: string
  message: string
  typewriter?: boolean
  onDone?: () => void
  /** Notifies when typing starts/stops (e.g. to drive the avatar state). */
  onTypingChange?: (typing: boolean) => void
  className?: string
}

const MS_PER_CHAR = 33 // ~30 characters per second

// Only strong/em/a/p markdown is rendered in the briefing box; paragraphs
// become inline spans so the whole greeting flows as one paragraph. Raw
// HTML is never rendered (react-markdown default).
const MARKDOWN_COMPONENTS = {
  strong: ({ children }: React.ComponentProps<'strong'>) => (
    <strong className="font-semibold text-(--text)">{children}</strong>
  ),
  em: ({ children }: React.ComponentProps<'em'>) => <em>{children}</em>,
  a: ({ href, children }: React.ComponentProps<'a'>) => (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="text-(--gold-text) transition-colors duration-150 hover:text-(--text) hover:underline hover:decoration-(--underline) hover:decoration-2 hover:underline-offset-[5px]"
    >
      {children}
    </a>
  ),
  p: ({ children }: React.ComponentProps<'p'>) => <span>{children}</span>,
}

function stripMarkdownMarkers(text: string): string {
  return text.replace(/\*\*/g, '').replace(/\*/g, '')
}

export function AgentSpeech({
  title,
  message,
  typewriter = true,
  onDone,
  onTypingChange,
  className,
}: AgentSpeechProps) {
  const reducedMotion = useReducedMotion()
  const instant = !typewriter || reducedMotion
  // Emoji never reach the UI, even if the model emits them.
  const cleanMessage = stripEmoji(message)
  const cleanTitle = stripEmoji(title)
  const [shownLength, setShownLength] = useState(instant ? cleanMessage.length : 0)
  const doneRef = useRef(false)
  const lengthRef = useRef(0)
  const onDoneRef = useRef(onDone)
  const onTypingChangeRef = useRef(onTypingChange)

  useEffect(() => {
    onDoneRef.current = onDone
    onTypingChangeRef.current = onTypingChange
  }, [onDone, onTypingChange])

  const finish = useCallback(() => {
    lengthRef.current = cleanMessage.length
    setShownLength(cleanMessage.length)
    if (!doneRef.current) {
      doneRef.current = true
      onDoneRef.current?.()
      onTypingChangeRef.current?.(false)
    }
  }, [cleanMessage])

  useEffect(() => {
    doneRef.current = false
    if (instant) {
      finish()
      return
    }
    lengthRef.current = 0
    setShownLength(0)
    if (!cleanMessage) return
    onTypingChangeRef.current?.(true)
    const interval = window.setInterval(() => {
      lengthRef.current += 1
      if (lengthRef.current >= cleanMessage.length) {
        window.clearInterval(interval)
        finish()
        return
      }
      setShownLength(lengthRef.current)
    }, MS_PER_CHAR)
    return () => {
      window.clearInterval(interval)
      onTypingChangeRef.current?.(false)
    }
    // finish identity changes with message; restarting on message is intended.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cleanMessage, instant])

  const finished = instant || shownLength >= cleanMessage.length
  // While typing, markdown markers would flash as raw "**" — strip them from
  // the partial slice; the finished text renders as real markdown.
  const visible = finished
    ? cleanMessage
    : stripMarkdownMarkers(cleanMessage.slice(0, shownLength))

  return (
    <div className={cn('min-w-0 text-left', className)}>
      <div className="min-w-0">
        <div aria-live="polite" aria-atomic="true">
          {/* Screen readers get the full plain message once, not letter by letter. */}
          <p className="sr-only">{stripMarkdownMarkers(cleanMessage)}</p>
          <p
            aria-hidden="true"
            className="cursor-pointer text-[15px] leading-[1.5] break-words text-(--text)"
            onClick={finish}
            title="Show full message"
          >
            {cleanTitle && <strong className="font-semibold">{cleanTitle}</strong>}
            {cleanTitle && cleanMessage ? ' ' : null}
            <ReactMarkdown components={MARKDOWN_COMPONENTS}>{visible}</ReactMarkdown>
          </p>
        </div>
      </div>
    </div>
  )
}
