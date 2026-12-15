import { useCallback, useEffect, useRef, useState } from 'react'
import { useReducedMotion } from '@/hooks/useReducedMotion'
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
  const [shownLength, setShownLength] = useState(instant ? message.length : 0)
  const doneRef = useRef(false)
  const lengthRef = useRef(0)
  const onDoneRef = useRef(onDone)
  const onTypingChangeRef = useRef(onTypingChange)

  useEffect(() => {
    onDoneRef.current = onDone
    onTypingChangeRef.current = onTypingChange
  }, [onDone, onTypingChange])

  const finish = useCallback(() => {
    lengthRef.current = message.length
    setShownLength(message.length)
    if (!doneRef.current) {
      doneRef.current = true
      onDoneRef.current?.()
      onTypingChangeRef.current?.(false)
    }
  }, [message])

  useEffect(() => {
    doneRef.current = false
    if (instant) {
      finish()
      return
    }
    lengthRef.current = 0
    setShownLength(0)
    if (!message) return
    onTypingChangeRef.current?.(true)
    const interval = window.setInterval(() => {
      lengthRef.current += 1
      if (lengthRef.current >= message.length) {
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
  }, [message, instant])

  return (
    <div className={cn('min-w-0 text-right', className)}>
      {/* Text wrapper: the block grows with the text and wraps when needed. */}
      <div className="min-w-0">
        <p className="text-[15px] font-semibold text-(--text)">{title}</p>
        <div aria-live="polite" aria-atomic="true">
          {/* Screen readers get the full message once, not letter by letter. */}
          <p className="sr-only">{message}</p>
          <p
            aria-hidden="true"
            className="mt-0.5 cursor-pointer text-sm leading-snug break-words text-(--text-muted)"
            onClick={finish}
            title="Show full message"
          >
            {instant ? message : message.slice(0, shownLength)}
          </p>
        </div>
      </div>
    </div>
  )
}
