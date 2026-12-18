import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { AgentAvatar } from '@/components/agent/AgentAvatar'
import { agentColorValue, type AgentColor } from '@/components/agent/agentAppearance'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { Button } from '@/components/ui/button'
import { useUiStore } from '@/stores/ui-store'
import { cn } from '@/lib/utils'

export interface ChatAgentOption {
  slug: string
  name: string
  color_key?: AgentColor | null
}

export interface ChatHistoryOption {
  id: string
  agent_slug: string
  role: 'user' | 'assistant'
  text: string
  subagent_summary: string | null
  created_at: string
}

/** Stored history is the base; session-only messages (events, the turn
 * in flight) join it, deduplicated against their stored twins. */
function mergeMessages(
  history: ChatHistoryOption[],
  session: ReturnType<typeof useUiStore.getState>['chatMessages'],
) {
  const stored = history.map((m) => ({
    id: m.id,
    role: (m.role === 'assistant' ? 'agent' : 'user') as 'user' | 'agent',
    agent: m.agent_slug,
    summary: m.subagent_summary ?? undefined,
    text: m.text,
    at: Date.parse(m.created_at) || 0,
  }))
  const unmatched = [...stored]
  const extra = session.filter((message) => {
    const idx = unmatched.findIndex(
      (d) =>
        d.role === message.role &&
        (d.agent ?? 'neuro') === (message.agent ?? 'neuro') &&
        d.text === message.text &&
        Math.abs(d.at - message.at) < 10 * 60_000,
    )
    if (idx >= 0) unmatched.splice(idx, 1)
    return true
  })
  return [...stored, ...extra].sort((a, b) => a.at - b.at)
}

/**
 * Fullscreen chat layer: a fixed themed-gradient layer over the whole
 * viewport (not a popup). Focusing the dock composer opens it; the footer
 * composer and the avatar column stay visible above it. The agent rail on
 * the right (a row on phones) picks who the composer talks to — Neuro by
 * default, any worker agent directly. Messages are session-only store
 * state, filtered to the active agent; durable context lives in the DB
 * (Neuro memory / domain documents), never in a reloaded transcript.
 */
export function ChatOverlay({
  open,
  onClose,
  agents = [],
  history = [],
}: {
  open: boolean
  onClose: () => void
  agents?: ChatAgentOption[]
  history?: ChatHistoryOption[]
}) {
  const messages = useUiStore((state) => state.chatMessages)
  const chatPending = useUiStore((state) => state.chatPending)
  const agentPendingAt = useUiStore((state) => state.agentPendingAt)
  const agentPendingLabel = useUiStore((state) => state.agentPendingLabel)
  const chatAgent = useUiStore((state) => state.chatAgent)
  const setChatAgent = useUiStore((state) => state.setChatAgent)
  const chatModify = useUiStore((state) => state.chatModify)
  const setChatModify = useUiStore((state) => state.setChatModify)
  const chatClarify = useUiStore((state) => state.chatClarify)
  const setChatClarify = useUiStore((state) => state.setChatClarify)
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

  // Neuro leads the rail; workers follow by name.
  const orderedAgents = [...agents].sort((a, b) =>
    a.slug === 'neuro' ? -1 : b.slug === 'neuro' ? 1 : a.name.localeCompare(b.name),
  )
  const activeAgent = agents.find((agent) => agent.slug === chatAgent)
  const activeName = activeAgent?.name ?? (chatAgent === 'neuro' ? 'Neuro' : chatAgent)
  const activeColor = agentColorValue(activeAgent?.color_key)
  const modifying = chatModify !== null && chatModify.agentSlug === chatAgent
  const clarifying = chatClarify !== null && chatClarify.agentSlug === chatAgent

  const merged = mergeMessages(history, messages)
  const displayed = merged.filter((message) => (message.agent ?? 'neuro') === chatAgent)
  const historyDates = [...new Set(displayed.map((m) => new Date(m.at).toDateString()))]
  const pending = chatPending || agentPendingAt !== null
  const pendingLabel = chatPending ? `${activeName} is thinking` : (agentPendingLabel ?? `${activeName} is thinking`)

  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [displayed.length, pending, open])

  if (!mounted) return null

  return (
    <div
      role="dialog"
      aria-label={`${activeName} chat`}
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
          <span
            className={cn(
              'cut-sm font-heading px-2.5 py-[3px] text-[11px] font-semibold tracking-[0.22em]',
              chatAgent === 'neuro' ? 'bg-gold text-on-gold' : 'bg-secondary text-text',
            )}
            style={chatAgent === 'neuro' ? undefined : activeColor ? { backgroundColor: activeColor } : undefined}
          >
            {activeName.toUpperCase()}
          </span>
          {modifying && (
            <span className="text-text-muted min-w-0 truncate text-xs">
              Modifying: <span className="text-text font-medium">{chatModify.title}</span>
            </span>
          )}
          {clarifying && (
            <span className="text-text-muted min-w-0 truncate text-xs">
              {chatClarify.title ? `${chatClarify.title} — ` : ''}
              <span className="text-text font-medium">{chatClarify.question}</span>
            </span>
          )}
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

        <div className="flex min-h-0 flex-1 flex-col gap-3 laptop:flex-row laptop:gap-5">
          <aside
            aria-label="History by day"
            className="hidden w-40 shrink-0 flex-col gap-1 pt-5 laptop:flex"
          >
            <p className="section-label mb-2">History</p>
            {historyDates.map((day) => (
              <button
                key={day}
                type="button"
                className="text-text-muted hover:bg-secondary-hover hover:text-text rounded-thumb px-2 py-1 text-left text-xs transition-colors"
                onClick={() => {
                  const first = displayed.find((m) => new Date(m.at).toDateString() === day)
                  if (first) {
                    document
                      .getElementById(`chat-message-${first.id}`)
                      ?.scrollIntoView({ block: 'center' })
                  }
                }}
              >
                {new Date(day).toLocaleDateString('en-GB', {
                  weekday: 'short',
                  day: 'numeric',
                  month: 'short',
                })}
              </button>
            ))}
          </aside>

          <aside
            aria-label="Agents"
            className="flex shrink-0 gap-1 overflow-x-auto pt-3 laptop:w-24 laptop:flex-col laptop:overflow-visible laptop:pt-5"
          >
            {orderedAgents.map((agent) => {
              const active = agent.slug === chatAgent
              const color = agentColorValue(agent.color_key)
              return (
                <button
                  key={agent.slug}
                  type="button"
                  aria-label={`Chat with ${agent.name}`}
                  aria-pressed={active}
                  onClick={() => setChatAgent(agent.slug)}
                  className={cn(
                    'flex shrink-0 flex-col items-center gap-1 rounded-chat px-2 py-2 transition-colors',
                    active
                      ? 'bg-secondary-hover text-text'
                      : 'text-text-muted hover:bg-secondary-hover hover:text-text',
                  )}
                >
                  <span
                    className="rounded-full p-0.5"
                    style={
                      color
                        ? { backgroundColor: `color-mix(in srgb, ${color} 28%, transparent)` }
                        : undefined
                    }
                  >
                    <AgentAvatar size={44} state="idle" />
                  </span>
                  <span
                    className="size-2 rounded-full"
                    style={{ backgroundColor: color ?? 'var(--gold)' }}
                  />
                  <span className="max-w-20 truncate text-[11px] font-medium">{agent.name}</span>
                </button>
              )
            })}
          </aside>

          <div
            ref={scrollRef}
            className="flex min-h-0 min-w-0 flex-1 [scrollbar-gutter:stable] flex-col gap-4 overflow-y-auto px-3 py-5 pr-4"
            aria-live="polite"
          >
            {clarifying && (
              <div className="border-edge bg-surface-card text-text shadow-highlight self-stretch rounded-chat border px-4 py-3 text-sm">
                <span className="text-gold-text block text-[11px] font-semibold">
                  {activeName} asks
                </span>
                {chatClarify.question}
                <span className="text-text-muted block text-xs">
                  Answer here and {activeName} will remember it as a rule for next time.
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="mt-1 -ml-2"
                  onClick={() => setChatClarify(null)}
                >
                  Skip question
                </Button>
              </div>
            )}
            {modifying && (
              <div className="border-edge bg-surface-card text-text shadow-highlight self-stretch rounded-chat border px-4 py-3 text-sm">
                <span className="font-semibold">Modifying this proposal:</span> {chatModify.title}
                <span className="text-text-muted block text-xs">
                  Describe the changes you want. Nothing is applied until you accept the revised
                  proposal in Briefing.
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="mt-1 -ml-2"
                  onClick={() => setChatModify(null)}
                >
                  Stop modifying
                </Button>
              </div>
            )}
            {displayed.length === 0 && !pending && (
              <p className="text-text-muted self-center text-sm">
                Talk to {activeName} — ask about{' '}
                {chatAgent === 'neuro' ? 'training, food, money, or anything else' : 'its domain'}.
              </p>
            )}
            {displayed.map((message) => {
              const speakerSlug = message.agent ?? 'neuro'
              const speakerName =
                agents.find((agent) => agent.slug === speakerSlug)?.name ??
                (speakerSlug === 'neuro' ? 'Neuro' : speakerSlug)
              const speakerColor = agentColorValue(
                agents.find((agent) => agent.slug === speakerSlug)?.color_key,
              )
              return (
                <div
                  key={message.id}
                  id={`chat-message-${message.id}`}
                  className={cn(
                    'rounded-chat max-w-[88%] px-4 py-3 text-sm leading-snug whitespace-pre-line laptop:max-w-[75%]',
                    message.role === 'agent'
                      ? 'border-edge bg-surface-card text-text shadow-highlight self-start border'
                      : 'bg-gold text-on-gold self-end font-medium',
                  )}
                >
                  {message.role === 'agent' && (
                    <span
                      className={cn(
                        'mb-1 block text-[11px] font-semibold',
                        speakerSlug === 'neuro' && 'text-gold-text',
                      )}
                      style={speakerSlug === 'neuro' ? undefined : speakerColor ? { color: speakerColor } : undefined}
                    >
                      {speakerName}
                    </span>
                  )}
                  {message.summary && (
                    <div className="border-gold mb-2 border-l-2 pl-2">
                      <span className="text-gold-text block text-[11px] font-semibold">
                        Domain summary
                      </span>
                      <span className="text-text-muted text-xs whitespace-pre-line">
                        {message.summary}
                      </span>
                    </div>
                  )}
                  {message.text}
                </div>
              )
            })}
            {pending && (
              <div className="rounded-chat border-edge bg-surface-card shadow-highlight self-start border px-3.5 py-2.5">
                <CoreLoader variant="inline" size={36} label={pendingLabel} />
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
