import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { Button } from '@/components/ui/button'
import { useUiStore } from '@/stores/ui-store'
import { cn } from '@/lib/utils'

/**
 * Fullscreen chat layer: a fixed themed-gradient layer over the whole
 * viewport (not a popup). Focusing the dock composer opens it; the
 * footer composer and the avatar column stay visible above it.
 * Messages are session-only store state — durable context lives in
 * Neuro's DB memory, never in a reloaded transcript. The thread is
 * append-only by explicit steps (user bubble → thinking bubble →
 * reply bubble replaces thinking); event messages (food, briefings)
 * are appended to the same thread when they arrive.
 */
export function ChatOverlay({ open, onClose }: { open: boolean; onClose: () => void }) {
  const messages = useUiStore((state) => state.chatMessages)
  const chatPending = useUiStore((state) => state.chatPending)
  const agentPendingAt = useUiStore((state) => state.agentPendingAt)
  const agentPendingLabel = useUiStore((state) => state.agentPendingLabel)
  const scrollRef = useRef<HTMLDivElement>(null)
  const [mounted, setMounted] = useState(open)

  useEffect(() => {
    if (open) {
      setMounted(true)
      return
    }
    const timeout = window.setTimeout(() => setMounted(false), 200)
    return () => window.clearTimeout(timeout)
  }, [open])

  const displayed = messages
  const pending = chatPending || agentPendingAt !== null
  const pendingLabel = chatPending
    ? 'Neuro is thinking'
    : (agentPendingLabel ?? 'Neuro is thinking')

  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [displayed.length, pending, open])

  if (!mounted) return null

  return (
    <div
      role="dialog"
      aria-label="Neuro chat"
      data-chat-overlay
      className={cn(
        'bg-app-gradient fixed inset-0 z-30 transition-opacity duration-200 motion-reduce:transition-none',
        open ? 'opacity-100' : 'pointer-events-none opacity-0',
      )}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div
        className={cn(
          'mx-auto flex h-full min-h-0 w-full max-w-[min(960px,94vw)] flex-col px-3 pt-5 pb-32 transition-transform duration-200 motion-reduce:transition-none laptop:px-4',
          open ? 'translate-y-0' : 'translate-y-2',
        )}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center gap-2.5">
          <span className="cut-sm bg-gold font-heading text-on-gold px-2.5 py-[3px] text-[11px] font-semibold tracking-[0.22em]">
            NEURO
          </span>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="ml-auto shrink-0"
            aria-label="Close chat"
            onClick={onClose}
          >
            <X />
          </Button>
        </div>

        <div
          ref={scrollRef}
          className="flex min-h-0 flex-1 [scrollbar-gutter:stable] flex-col gap-4 overflow-y-auto px-3 py-5 pr-4"
          aria-live="polite"
        >
          {displayed.length === 0 && !pending && (
            <p className="text-text-muted self-center text-sm">
              Talk to Neuro — ask about training, food, money, or anything else.
            </p>
          )}
          {displayed.map((message) => (
            <div
              key={message.id}
              className={cn(
                'rounded-chat max-w-[88%] px-4 py-3 text-sm leading-snug whitespace-pre-line laptop:max-w-[75%]',
                message.role === 'neuro'
                  ? 'border-edge bg-surface-card text-text shadow-highlight self-start border'
                  : 'bg-gold text-on-gold self-end font-medium',
              )}
            >
              {message.role === 'neuro' && (
                <span className="text-gold-text mb-1 block text-[11px] font-semibold">Neuro</span>
              )}
              {message.text}
            </div>
          ))}
          {pending && (
            <div className="rounded-chat border-edge bg-surface-card shadow-highlight self-start border px-3.5 py-2.5">
              <CoreLoader variant="inline" size={36} label={pendingLabel} />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
