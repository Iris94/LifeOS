import { useCallback, useId, useRef, useState } from 'react'
import { Mic } from 'lucide-react'
import { TriangleMark } from '@/components/brand/TriangleMark'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { SuggestionChips } from './SuggestionChips'

interface ChatComposerProps {
  agentName?: string
  placeholder?: string
  suggestions?: string[]
  onSend: (text: string) => void | Promise<void>
  /** Fired when the input gains focus (opens the chat overlay in the shell). */
  onFocus?: () => void
  onVoice?: () => void
  disabled?: boolean
  isSending?: boolean
  variant?: 'dock' | 'page'
  autoFocus?: boolean
  className?: string
}

/** Reusable chat box used in the dashboard dock and later on the chat page. */
export function ChatComposer({
  agentName = 'Neuro',
  placeholder,
  suggestions,
  onSend,
  onFocus,
  onVoice,
  disabled = false,
  isSending = false,
  variant = 'dock',
  autoFocus = false,
  className,
}: ChatComposerProps) {
  const [text, setText] = useState('')
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const inputId = useId()

  const autoResize = useCallback(() => {
    const textarea = textareaRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    // Cap at four lines (~96px) so the dock stays a slim bar over the
    // content — the chat layer below reserves space for exactly this.
    textarea.style.height = `${Math.min(textarea.scrollHeight, 96)}px`
  }, [])

  const send = useCallback(
    async (raw: string) => {
      const trimmed = raw.trim()
      if (!trimmed || disabled || isSending) return
      // Clear immediately: the message is already visible as a bubble
      // in the thread, and a long sub-agent chain must not leave the
      // sent text sitting in the box looking unsent. Restored on error.
      setText('')
      requestAnimationFrame(autoResize)
      try {
        await onSend(trimmed)
      } catch {
        setText(trimmed)
        requestAnimationFrame(autoResize)
      }
    },
    [autoResize, disabled, isSending, onSend],
  )

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault()
    void send(text)
  }

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void send(text)
    }
  }

  return (
    <div className={cn(variant === 'dock' && 'mx-auto w-full max-w-170', className)}>
      {suggestions && suggestions.length > 0 && (
        <SuggestionChips
          items={suggestions}
          onPick={(item) => void send(item)}
          className="mb-2.5"
        />
      )}
      <form onSubmit={handleSubmit}>
        <GlassPanel
          variant="card"
          padding="sm"
          className={cn(
            'flex items-center gap-2 p-2 pl-[18px] backdrop-blur-md max-laptop:backdrop-blur-none',
            // The desktop dock floats over the content: faded until it is used.
            // Opacity sits on the panel itself, a faded parent would turn off
            // its backdrop blur.
            variant === 'dock' &&
              'transition-opacity duration-200 focus-within:opacity-100 hover:opacity-100 motion-reduce:transition-none',
            variant === 'dock' && !isSending && text.length === 0 && 'laptop:opacity-60',
          )}
        >
          <label htmlFor={inputId} className="sr-only">
            Message to {agentName}
          </label>
          <Textarea
            ref={textareaRef}
            id={inputId}
            value={text}
            onChange={(event) => {
              setText(event.target.value)
              autoResize()
            }}
            onKeyDown={handleKeyDown}
            placeholder={placeholder ?? `Talk to ${agentName}…`}
            disabled={disabled}
            onFocus={onFocus}
            autoFocus={autoFocus}
            rows={1}
            spellCheck={false}
            autoCorrect="off"
            aria-label={`Message to ${agentName}`}
            className="max-h-24 min-h-0 flex-1 resize-none overflow-y-auto border-transparent bg-transparent px-2.5 py-1.5 tracking-[0.02em] focus-visible:border-gold laptop:not-focus:placeholder:text-text-muted"
          />
          {onVoice && (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              onClick={onVoice}
              aria-label="Voice input"
              className="shrink-0"
            >
              <Mic />
            </Button>
          )}
          <Button
            type="submit"
            variant="primary"
            size="icon"
            disabled={disabled || isSending || text.trim().length === 0}
            aria-label="Send message"
            className="h-10 w-11 shrink-0"
          >
            <TriangleMark size={14} className="text-on-gold" />
          </Button>
        </GlassPanel>
      </form>
    </div>
  )
}
