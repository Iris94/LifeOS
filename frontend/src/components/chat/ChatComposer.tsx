import { useCallback, useId, useRef, useState } from 'react'
import { Loader2, Mic } from 'lucide-react'
import { TriangleMark } from '@/components/brand/TriangleMark'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { useReducedMotion } from '@/hooks/useReducedMotion'
import { cn } from '@/lib/utils'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { SuggestionChips } from './SuggestionChips'

interface ChatComposerProps {
  agentName?: string
  placeholder?: string
  suggestions?: string[]
  onSend: (text: string) => void | Promise<void>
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
  const reducedMotion = useReducedMotion()

  const autoResize = useCallback(() => {
    const textarea = textareaRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    // Cap at five lines (~120px).
    textarea.style.height = `${Math.min(textarea.scrollHeight, 120)}px`
  }, [])

  const send = useCallback(
    async (raw: string) => {
      const trimmed = raw.trim()
      if (!trimmed || disabled || isSending) return
      try {
        await onSend(trimmed)
        setText('')
        requestAnimationFrame(autoResize)
      } catch {
        // Keep the text so the user can retry.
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
          className="flex items-center gap-2 p-2 pl-[18px] backdrop-blur-md"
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
            disabled={disabled || isSending}
            autoFocus={autoFocus}
            rows={1}
            aria-label={`Message to ${agentName}`}
            className="max-h-30 flex-1 resize-none overflow-y-auto rounded-none border-0 bg-transparent px-2.5 py-2 shadow-none placeholder:text-(--text-muted) focus-visible:bg-transparent focus-visible:ring-0"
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
            className="h-11 w-[46px] shrink-0"
          >
            {isSending && !reducedMotion ? (
              <Loader2 className="animate-spin" aria-hidden="true" />
            ) : (
              <TriangleMark size={14} className="text-(--on-gold)" />
            )}
          </Button>
        </GlassPanel>
      </form>
    </div>
  )
}
