import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { AgentAvatar } from '@/components/agent/AgentAvatar'
import { AgentInfoLink } from '@/components/agent/AgentInfoLink'
import { DomainAvatar } from '@/components/agent/DomainAvatar'
import { identityText } from '@/components/widgets/facet'
import { AgentActivity } from './AgentActivity'
import { agentColorValue, type AgentColor } from '@/components/agent/agentAppearance'
import { InlineError } from '@/components/feedback/InlineError'
import { useChatActionMutation } from '@/features/dashboard/api'
import type { ChatAction, ChatConversation } from '@/features/dashboard/schemas'
import { Button } from '@/components/ui/button'
import { useUiStore } from '@/stores/ui-store'
import { cn } from '@/lib/utils'

export interface ChatAgentOption {
  slug: string
  name: string
  color_key?: AgentColor | null
  domain?: string | null
}

export interface ChatHistoryOption {
  id: string
  agent_slug: string
  role: 'user' | 'assistant'
  text: string
  subagent_summary: string | null
  created_at: string
}

/**
 * Stored history is the base; session-only messages (the turn in flight)
 * join it, deduplicated against their stored twins:
 * - same message id as a stored row → the stored row wins (it carries
 *   e.g. the Domain summary block);
 * - session segments whose turnId is the stored assistant id → dropped
 *   once the turn is in history, so the DB tok (final + summary) shows
 *   instead of the session beats, in the right order;
 * - otherwise a one-to-one (role, agent, text, ±10 min) match against a
 *   not-yet-matched stored row (the optimistic user bubble vs its DB twin).
 * Stable sort keeps stored-before-session and append order on equal times.
 */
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
  const storedIds = new Set(stored.map((m) => m.id))
  const unmatched = [...stored]
  const extra = session.filter((message) => {
    if (storedIds.has(message.id)) {
      const idx = unmatched.findIndex((d) => d.id === message.id)
      if (idx >= 0) unmatched.splice(idx, 1)
      return false
    }
    if (message.turnId && storedIds.has(message.turnId)) {
      return false
    }
    const idx = unmatched.findIndex(
      (d) =>
        d.role === message.role &&
        (d.agent ?? 'neuro') === (message.agent ?? 'neuro') &&
        d.text === message.text &&
        Math.abs(d.at - message.at) < 10 * 60_000,
    )
    if (idx >= 0) unmatched.splice(idx, 1)
    return idx < 0
  })
  return [...stored, ...extra].sort((a, b) => a.at - b.at)
}

/**
 * Fullscreen chat layer: a fixed themed-gradient layer over the whole
 * viewport (not a popup). Focusing the dock composer opens it; the footer
 * composer stays visible above it. Three columns on desktop — history
 * (left), the conversation (centre, widest), and Neuro's avatar with the
 * domain agents under it (right); the two side panels are equally wide,
 * so the centre column (and the centred footer composer) stay centred on
 * the screen. Neuro is the only conversational surface: workers never
 * take the chat over — they answer through delegation, and their bubbles
 * appear in this same thread. The right panel shows them as indicators
 * (the working one lights up while it runs), never as chat targets.
 */
const ACTION_KIND_LABELS: Record<string, string> = {
  create_event: 'Create event',
  update_event: 'Update event',
  delete_event: 'Delete event',
  create_note: 'Add note',
  complete_note: 'Complete note',
  delete_note: 'Delete note',
  create_goal: 'Create goal',
  create_project: 'Create project',
  update_project: 'Edit project',
  delete_project: 'Delete project',
  project_work_now: 'Work on it now',
  project_work_tonight: 'Work on it tonight',
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' ? (value as Record<string, unknown>) : {}
}

function fieldText(record: Record<string, unknown>, key: string): string {
  const value = record[key]
  return value === null || value === undefined ? '' : String(value)
}

function formatActionItem(item: Record<string, unknown>): string {
  const kind = fieldText(item, 'kind')
  const payload = asRecord(item.payload)
  const label = ACTION_KIND_LABELS[kind] ?? kind
  if (kind === 'create_goal') {
    const amount = fieldText(payload, 'target_amount_bam')
    const date = fieldText(payload, 'target_date')
    return `${label}: ${fieldText(payload, 'title')}${date ? ` • ${date}` : ''}${amount ? ` • ${amount} KM` : ''}`
  }
  if (kind === 'create_note') {
    return `${label}: ${fieldText(asRecord(payload.note), 'text')}`
  }
  if (kind.includes('project')) {
    // What exactly will be written or ordered, so it can be confirmed.
    const details = Object.entries(asRecord(payload.fields))
      .filter(([key]) => key !== 'title' || kind === 'update_project')
      .map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value ?? 'none'}`)
    const request = fieldText(payload, 'request')
    return [`${label}: ${fieldText(item, 'title')}`, ...details, request]
      .filter(Boolean)
      .join(' • ')
  }
  const event = asRecord(payload.event)
  const date = fieldText(event, 'event_date')
  const amount = fieldText(event, 'amount_bam')
  return `${label}: ${fieldText(event, 'title')}${date ? ` • ${date}` : ''}${amount ? ` • ${amount} KM` : ''}`
}

function ChatActionCard({ action }: { action: ChatAction }) {
  const confirm = useChatActionMutation('confirm')
  const dismiss = useChatActionMutation('dismiss')
  const undo = useChatActionMutation('undo')
  const busy = confirm.isPending || dismiss.isPending || undo.isPending
  const error = confirm.error ?? dismiss.error ?? undo.error
  const rawItems = Array.isArray(action.payload.items) ? action.payload.items : []
  const items = rawItems.filter(
    (item): item is Record<string, unknown> => typeof item === 'object' && item !== null,
  )
  const heading =
    action.status === 'pending'
      ? 'ACTION — CONFIRMATION NEEDED'
      : action.status === 'applied_auto'
        ? 'DONE — AUTO-APPLIED'
        : action.status.toUpperCase()
  return (
    <div className="rounded-chat laptop:max-w-[75%] border-edge bg-surface-card text-text shadow-highlight max-w-[88%] self-start border px-4 py-3 text-sm">
      <span className="text-gold-text block text-[11px] font-semibold">{heading}</span>
      <p className="mt-1 font-medium">{action.title}</p>
      {items.length > 0 && (
        <ul className="text-text-muted mt-1 list-disc space-y-0.5 pl-5 text-xs">
          {items.map((item, index) => (
            <li key={index}>{formatActionItem(item)}</li>
          ))}
        </ul>
      )}
      {error && (
        <InlineError className="mt-2">Could not update this action ({error.message}).</InlineError>
      )}
      {action.status === 'pending' && (
        <div className="mt-2.5 flex gap-2">
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={busy}
            onClick={() => confirm.mutate(action.id)}
          >
            Confirm
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={() => dismiss.mutate(action.id)}
          >
            Dismiss
          </Button>
        </div>
      )}
      {action.status === 'applied_auto' && (
        <div className="mt-2.5">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={() => undo.mutate(action.id)}
          >
            Undo
          </Button>
        </div>
      )}
    </div>
  )
}

export function ChatOverlay({
  open,
  onClose,
  agents = [],
  history = [],
  conversations = [],
  pendingActions = [],
  activeConversationId = null,
  onNewChat,
  onSelectConversation,
  onAcceptModified,
  onRejectModified,
  onKeepEditingModified,
}: {
  open: boolean
  onClose: () => void
  agents?: ChatAgentOption[]
  history?: ChatHistoryOption[]
  conversations?: ChatConversation[]
  pendingActions?: ChatAction[]
  activeConversationId?: string | null
  onNewChat?: () => void
  onSelectConversation?: (id: string | null) => void
  onAcceptModified?: () => void
  onRejectModified?: () => void
  onKeepEditingModified?: () => void
}) {
  const messages = useUiStore((state) => state.chatMessages)
  const chatPending = useUiStore((state) => state.chatPending)
  const chatPhase = useUiStore((state) => state.chatPhase)
  const agentPendingAt = useUiStore((state) => state.agentPendingAt)
  const agentPendingLabel = useUiStore((state) => state.agentPendingLabel)
  const chatAgent = useUiStore((state) => state.chatAgent)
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
  const modifying = chatModify !== null
  const clarifying = chatClarify !== null
  const clarifyAgentName =
    agents.find((agent) => agent.slug === chatClarify?.agentSlug)?.name ?? 'Neuro'

  const merged = mergeMessages(history, messages)
  // The main thread is Neuro's, but delegated workers' bubbles belong in
  // it too (their session segments) — only non-neuro user bubbles (legacy
  // direct chats) stay out of the Neuro view.
  const displayed = merged.filter(
    (message) =>
      (message.agent ?? 'neuro') === chatAgent ||
      (chatAgent === 'neuro' && message.role === 'agent'),
  )
  const pending = chatPending || agentPendingAt !== null
  // The panel card speaks for the phase agent while a turn runs — and
  // is absent entirely when nobody is working (no idle card).
  const phaseSlug = chatPhase?.agent ?? chatAgent
  const phaseAgent = agents.find((agent) => agent.slug === phaseSlug) ?? activeAgent
  const phaseName =
    phaseAgent?.name ?? (phaseSlug === 'neuro' ? 'Neuro' : phaseSlug)
  const phaseColor = agentColorValue(phaseAgent?.color_key)
  // The thread card speaks for the chat agent (Neuro) only: while a
  // worker runs it says Neuro is waiting, then answering — what the
  // worker itself does and says lives in the panel card, never
  // duplicated in the thread.
  const pendingLabel = !chatPhase
    ? (agentPendingLabel ?? `${activeName} is thinking`)
    : phaseSlug === 'neuro'
      ? chatPhase.label
      : chatPhase.summary
        ? 'Neuro is answering'
        : `Waiting for ${phaseName}…`

  useEffect(() => {
    // Scroll after layout settles (history fetch + fonts can still grow
    // the thread after the first paint), so opening a long earlier
    // conversation lands at the bottom, not the top.
    let inner = 0
    const outer = window.requestAnimationFrame(() => {
      inner = window.requestAnimationFrame(() => {
        const el = scrollRef.current
        if (el) el.scrollTop = el.scrollHeight
      })
    })
    return () => {
      window.cancelAnimationFrame(outer)
      window.cancelAnimationFrame(inner)
    }
  }, [displayed.length, pending, open, mounted, chatPhase?.label, chatPhase?.summary])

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
          // Full-width three-column layout at laptop+: equal side panels
          // (history / avatar+agents) around a centred, wider chat column.
          'laptop:max-w-none laptop:px-8 mx-auto flex h-full min-h-0 w-full max-w-[min(960px,94vw)] flex-col px-3 pt-5 pb-32 transition-transform duration-200 motion-reduce:transition-none laptop:pb-40',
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
            style={
              chatAgent === 'neuro'
                ? undefined
                : activeColor
                  ? { backgroundColor: activeColor }
                  : undefined
            }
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

        {/* The chat column is the widest but capped, so lines stay readable on
            big screens; the two side columns share what is left equally,
            which keeps the chat (and the composer under it) centred. */}
                    {modifying && (
              <div className="border-edge bg-surface-card text-text shadow-highlight rounded-chat border px-4 py-3 text-sm">
                <span className="font-semibold">Modifying this proposal:</span> {chatModify.title}
                {chatModify.revised ? (
                  <>
                    <span className="text-text-muted mt-1 block text-xs">
                      The agent revised it above. Accept to apply, reject to discard — or keep
                      editing.
                    </span>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <Button
                        type="button"
                        variant="primary"
                        size="sm"
                        disabled={pending}
                        onClick={() => onAcceptModified?.()}
                      >
                        Accept revision
                      </Button>
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        disabled={pending}
                        onClick={() => onRejectModified?.()}
                      >
                        Reject proposal
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={pending}
                        onClick={() => onKeepEditingModified?.()}
                      >
                        Keep editing
                      </Button>
                    </div>
                  </>
                ) : (
                  <>
                    <span className="text-text-muted block text-xs">
                      Describe the changes you want. Nothing is applied until you accept the revised
                      proposal.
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
                  </>
                )}
              </div>
            )}

        <div className="laptop:grid-cols-[minmax(14rem,1fr)_minmax(0,56rem)_minmax(14rem,1fr)] laptop:gap-6 desktop:grid-cols-[minmax(16rem,1fr)_minmax(0,64rem)_minmax(16rem,1fr)] laptop:grid flex min-h-0 flex-1 flex-col gap-3">
          <aside
            aria-label="Chat history"
            className="laptop:order-1 laptop:flex laptop:w-full laptop:max-w-80 hidden min-h-0 flex-col gap-1 pt-5"
          >
            <Button
              type="button"
              variant="secondary"
              className="mb-3 w-full justify-start"
              onClick={onNewChat}
            >
              New chat
            </Button>
            <p className="section-label mb-2">History</p>
            {conversations.length === 0 && (
              <p className="text-text-muted px-2 text-xs">No chats yet.</p>
            )}
            {conversations.map((conversation) => {
              const active = conversation.id === activeConversationId
              return (
                <button
                  key={conversation.id ?? 'legacy'}
                  type="button"
                  aria-current={active || undefined}
                  className={cn(
                    'rounded-thumb px-2 py-1.5 text-left text-xs transition-colors',
                    active
                      ? 'bg-secondary-hover text-text'
                      : 'text-text-muted hover:bg-secondary-hover hover:text-text',
                  )}
                  onClick={() => onSelectConversation?.(conversation.id)}
                >
                  <span className="block font-medium">
                    {new Date(conversation.started_at).toLocaleDateString('en-GB', {
                      weekday: 'short',
                      day: 'numeric',
                      month: 'short',
                    })}
                  </span>
                  <span className="text-text-muted mt-0.5 line-clamp-2 block text-[11px]">
                    {conversation.preview}
                  </span>
                </button>
              )
            })}
          </aside>

          <aside
            aria-label="Agents"
            className="laptop:order-3 laptop:flex-col laptop:items-center laptop:gap-1 laptop:overflow-x-visible laptop:pt-5 laptop:w-full laptop:max-w-80 laptop:justify-self-end laptop:min-h-0 laptop:pb-2 order-first flex min-w-0 shrink-0 gap-1 overflow-x-auto pt-3"
          >
            {/* Neuro's avatar heads the panel on desktop (the shell avatar
                column hides while the chat is open; this is the same
                component). On phones Neuro is just the first indicator. */}
            <div className="laptop:mb-3 laptop:flex hidden flex-col items-center gap-2">
              <AgentInfoLink
                title=""
                message=""
                messageId="chat-panel-neuro"
                avatarClassName="size-24 desktop:size-28"
              />
              <span className="text-text flex items-center gap-1.5 text-xs font-medium">
                <span aria-hidden="true" className="bg-gold size-2 rounded-full" />
                Neuro
              </span>
            </div>
            {orderedAgents.map((agent) => {
              const working = chatPhase?.agent === agent.slug
              const isNeuro = agent.slug === 'neuro'
              const color = agentColorValue(agent.color_key)
              return (
                <div
                  key={agent.slug}
                  data-agent-indicator={agent.slug}
                  aria-label={agent.name}
                  aria-current={working || undefined}
                  className={cn(
                    'rounded-chat laptop:w-full laptop:flex-row laptop:justify-start laptop:gap-2.5 laptop:px-3 flex shrink-0 flex-col items-center gap-1 px-2 py-2 transition-colors',
                    isNeuro && 'laptop:hidden',
                    'text-text',
                    working && 'bg-secondary-hover',
                  )}
                >
                  {isNeuro ? (
                    <AgentAvatar size={40} state="idle" />
                  ) : (
                    <DomainAvatar domain={agent.domain} color={color} />
                  )}
                  <span className="laptop:max-w-none max-w-20 truncate text-xs font-medium">
                    {agent.name}
                  </span>
                </div>
              )
            })}
            {/* The working agent's strip sits at the foot of the panel,
                away from the list, so the list never jumps. */}
            {chatPhase && (
              <div className="laptop:block mt-auto hidden w-full pt-4">
                <AgentActivity
                  agentName={phaseName}
                  color={phaseColor}
                  domain={phaseAgent?.domain}
                  isNeuro={phaseSlug === 'neuro'}
                  label={chatPhase.label}
                  summary={chatPhase.summary}
                  className="w-full"
                />
              </div>
            )}
          </aside>

          <div
            ref={scrollRef}
            className="order-2 flex min-h-0 min-w-0 flex-1 [scrollbar-gutter:stable] flex-col gap-6 overflow-y-auto px-3 py-5 pr-4"
            aria-live="polite"
          >
            {clarifying && (
              <div className="border-edge bg-surface-card text-text shadow-highlight rounded-chat self-stretch border px-4 py-3 text-sm">
                <span className="text-gold-text block text-[11px] font-semibold">
                  {clarifyAgentName} asks
                </span>
                {chatClarify.question}
                <span className="text-text-muted block text-xs">
                  Answer here — Neuro will pass it to {clarifyAgentName}, who will remember it as a
                  rule for next time.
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
            {displayed.length === 0 && !pending && (
              <p className="text-text-muted self-center text-sm">
                Talk to {activeName} — ask about training, food, money, or anything else.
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
                    'laptop:max-w-[75%] max-w-[88%] px-4 py-3 text-sm leading-relaxed whitespace-pre-line',
                    message.role === 'agent'
                      ? 'bg-bubble text-text rounded-r-chat self-start border-l-[3px]'
                      : 'bg-bubble-user text-on-bubble-user rounded-chat self-end',
                  )}
                  style={
                    message.role === 'agent'
                      ? {
                          borderLeftColor:
                            speakerSlug === 'neuro' ? 'var(--gold)' : (speakerColor ?? 'var(--btn-2)'),
                        }
                      : undefined
                  }
                >
                  {message.role === 'agent' && (
                    <span
                      className={cn(
                        'mb-1 block text-[11px] font-semibold',
                        speakerSlug === 'neuro' && 'text-gold-text',
                      )}
                      style={
                        speakerSlug === 'neuro'
                          ? undefined
                          : speakerColor
                            ? { color: identityText(speakerColor) }
                            : undefined
                      }
                    >
                      {speakerName}
                    </span>
                  )}
                  {message.text}
                </div>
              )
            })}
            {pendingActions.map((action) => (
              <ChatActionCard key={action.id} action={action} />
            ))}
            {pending && (
              <AgentActivity
                agentName={activeName}
                color={activeColor}
                domain={activeAgent?.domain}
                isNeuro={chatAgent === 'neuro'}
                label={pendingLabel}
                className="laptop:max-w-[75%] w-full self-start"
              />
            )}
            {/* End spacer: the floating composer overlays the bottom of
                the scroll viewport; without this the last bubble can
                sit half-hidden behind it at maximum scroll. */}
            <div aria-hidden="true" className="h-40 shrink-0" />
          </div>
        </div>
      </div>
    </div>
  )
}
