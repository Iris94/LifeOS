import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Bot, X } from 'lucide-react'
import { Outlet } from 'react-router'
import { Button } from '@/components/ui/button'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { ChatComposer } from '@/components/chat/ChatComposer'
import { ChatOverlay } from '@/components/chat/ChatOverlay'
import { DayGradient } from '@/components/background/DayGradient'
// Decorative particles load as a separate chunk after the shell paints.
const NeuralBackground = lazy(() =>
  import('@/components/background/NeuralBackground').then((m) => ({
    default: m.NeuralBackground,
  })),
)
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { useFoodAnalysisWatcher } from '@/features/body/useFoodAnalysis'
import { useChatHistoryQuery, useChatMutation, useEventsCountQuery } from '@/features/dashboard/api'
import { useAgentsQuery } from '@/features/settings/api'
import { LAPTOP_QUERY, useMediaQuery } from '@/hooks/useMediaQuery'
import { useUiStore } from '@/stores/ui-store'
import { stripEmoji } from '@/lib/format'
import { AgentColumn } from './AgentColumn'
import { AppHeader } from './AppHeader'
import { NAV_GROUPS } from './nav-config'
import { Sidebar } from './Sidebar'

/**
 * Fixed dashboard shell. The side padding lives here, once, so the logo lines
 * up with the sidebar. Two columns: the main one (header, sidebar and the
 * routed content, centred at max 1920px) and the narrow one for Neuro. Only
 * the content scrolls, and routing swaps just the Outlet — the chrome never
 * re-mounts or moves.
 */
export function AppShell() {
  const agentMessage = useUiStore((state) => state.agentMessage)
  const agentMessageAt = useUiStore((state) => state.agentMessageAt)
  const agentPending = useUiStore((state) => state.agentPendingAt !== null)
  const agentPendingLabel = useUiStore((state) => state.agentPendingLabel)
  const chatOpen = useUiStore((state) => state.chatOpen)
  const setChatOpen = useUiStore((state) => state.setChatOpen)
  const setChatPending = useUiStore((state) => state.setChatPending)
  const appendChatMessage = useUiStore((state) => state.appendChatMessage)
  const chatAgent = useUiStore((state) => state.chatAgent)
  const chatModify = useUiStore((state) => state.chatModify)
  const setChatModify = useUiStore((state) => state.setChatModify)
  const chatClarify = useUiStore((state) => state.chatClarify)
  const setChatClarify = useUiStore((state) => state.setChatClarify)
  const isBelowLaptop = !useMediaQuery(LAPTOP_QUERY)
  const chatMutation = useChatMutation()
  const historyQuery = useChatHistoryQuery(chatAgent)
  const agentsQuery = useAgentsQuery()
  const chatAgents =
    agentsQuery.data && agentsQuery.data.length > 0
      ? agentsQuery.data
      : [{ slug: 'neuro', name: 'Neuro', color_key: null } as const]
  const activeAgentName =
    chatAgents.find((agent) => agent.slug === chatAgent)?.name ??
    (chatAgent === 'neuro' ? 'Neuro' : chatAgent)
  const eventsCountQuery = useEventsCountQuery()
  useFoodAnalysisWatcher()

  const footerRef = useRef<HTMLElement>(null)

  useEffect(() => {
    if (!chatOpen) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setChatOpen(false)
    }
    // Focus leaving both the footer composer and the overlay panel closes it.
    const onFocusIn = (event: FocusEvent) => {
      const target = event.target
      if (!(target instanceof Node)) return
      if (footerRef.current?.contains(target)) return
      if (document.querySelector('[data-chat-overlay]')?.contains(target)) return
      setChatOpen(false)
    }
    window.addEventListener('keydown', onKey)
    document.addEventListener('focusin', onFocusIn)
    return () => {
      window.removeEventListener('keydown', onKey)
      document.removeEventListener('focusin', onFocusIn)
    }
  }, [chatOpen, setChatOpen])
  const [dismissedAt, setDismissedAt] = useState<number | null>(null)

  // Event messages (food analysis, briefings) also land in the session
  // thread exactly once, when they arrive — chat replies never touch the
  // avatar bubble, they only exist in this thread.
  const lastEventAtRef = useRef<number | null>(null)
  useEffect(() => {
    if (agentMessage && agentMessageAt && lastEventAtRef.current !== agentMessageAt) {
      lastEventAtRef.current = agentMessageAt
      appendChatMessage('agent', agentMessage, 'neuro')
    }
  }, [agentMessage, agentMessageAt, appendChatMessage])

  // Explicit steps, in order: user bubble appears, thinking stays until
  // the server answers successfully, then the reply replaces thinking.
  // Footer chat answers only ever go to the thread, never to the avatar.
  const handleSend = async (text: string) => {
    setDismissedAt(null)
    const targetSlug = chatAgent
    const proposalId =
      chatModify !== null && chatModify.agentSlug === targetSlug ? chatModify.proposalId : null
    const clarification =
      chatClarify !== null && chatClarify.agentSlug === targetSlug
        ? { question: chatClarify.question, title: chatClarify.title, context: {} }
        : null
    appendChatMessage('user', text, targetSlug)
    setChatPending(true)
    try {
      const response = await chatMutation.mutateAsync({
        message: text,
        agent: targetSlug,
        proposal_id: proposalId,
        clarification,
      })
      if (response.segments && response.segments.length > 0) {
        // Delegated turn: show the dialogue beats as they were assembled.
        // The stored thread keeps only the final reply + summary field.
        for (const segment of response.segments) {
          appendChatMessage('agent', segment.text, segment.agent, {
            id:
              segment.kind === 'answer'
                ? (response.assistant_message_id ?? undefined)
                : undefined,
          })
        }
      } else {
        appendChatMessage('agent', response.reply || 'I have no answer for that.', response.agent, {
          id: response.assistant_message_id ?? undefined,
          summary: response.subagent_summary ?? undefined,
        })
      }
      if (proposalId) setChatModify(null)
      if (clarification) setChatClarify(null)
    } catch (error) {
      appendChatMessage(
        'agent',
        'I could not answer. Your message is still in the chat box, try again.',
        targetSlug,
      )
      throw error // ChatComposer keeps the typed text.
    } finally {
      setChatPending(false)
    }
  }

  const showToast =
    isBelowLaptop &&
    !chatOpen &&
    !agentPending &&
    agentMessage !== null &&
    dismissedAt !== agentMessageAt

  return (
    <div className="text-text relative flex h-dvh gap-4 overflow-hidden px-4 font-sans laptop:px-8">
      <DayGradient />
      <Suspense fallback={null}>
        <NeuralBackground />
      </Suspense>

      {/* Main column: takes everything next to the fixed-width agent column. */}
      <div className="flex min-w-0 flex-1 flex-col">
        <AppHeader />

        {/* Middle row: sidebar on the left, routed content next to it. Both
            run down to the bottom edge; only the content scrolls. */}
        <div className="relative z-10 flex min-h-0 flex-1 gap-4 pt-4 laptop:gap-3 laptop:pt-3 desktop:gap-4 desktop:pt-4">
          <div className="hidden shrink-0 pb-4 laptop:block">
            <Sidebar
              groups={NAV_GROUPS}
              briefingBadge={eventsCountQuery.data?.count ?? 0}
              className="w-[clamp(10.5rem,9.1vw,14.5rem)]"
            />
          </div>

          <div className="relative flex min-h-0 min-w-0 flex-1 flex-col">
            <main className="min-h-0 flex-1 overflow-y-auto pb-24 laptop:pb-0">
              <div className="mx-auto grid h-full w-full max-w-[1920px] grid-cols-12 gap-4 pb-4">
                <Outlet />
              </div>
            </main>
          </div>
        </div>
      </div>

      <AgentColumn />

      {/* Fullscreen themed chat layer (fixed, root level): covers the
          whole viewport; footer (z-60) and avatar column (z-40) stay visible. */}
      <ChatOverlay
        open={chatOpen}
        onClose={() => setChatOpen(false)}
        history={historyQuery.data ?? []}
        agents={chatAgents.map((agent) => ({
          slug: agent.slug,
          name: agent.name,
          color_key: agent.color_key ?? null,
        }))}
      />

      {/* Chat: docked under the content on phones/tablets, floating over
        it on desktop so the content keeps the full height. Only the
        composer itself takes pointer events there. */}
      <footer
        ref={footerRef}
        className="pointer-events-none fixed inset-x-0 bottom-0 z-[60] px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] laptop:bottom-8 laptop:pb-0"
      >
        <div className="pointer-events-auto mx-auto w-full max-w-[680px]">
          {isBelowLaptop && !chatOpen && agentPending && (
            <GlassPanel variant="pop" padding="none" className="mb-2.5 px-3.5 py-2">
              <CoreLoader
                variant="inline"
                size={40}
                label={agentPendingLabel ?? 'Neuro is thinking'}
              />
            </GlassPanel>
          )}
          {showToast && agentMessage && (
            <div
              role="status"
              className="rounded-nav border-edge bg-surface-pop text-text shadow-raised-pop mb-2.5 flex items-start gap-2.5 border bg-origin-border p-3.5 text-sm"
            >
              <Bot className="text-gold-text mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <p className="flex-1 leading-snug">
                <span className="font-semibold">Neuro: </span>
                {stripEmoji(agentMessage)}
              </p>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label="Dismiss Neuro reply"
                onClick={() => setDismissedAt(agentMessageAt)}
                className="shrink-0"
              >
                <X />
              </Button>
            </div>
          )}
          <ChatComposer
            agentName={activeAgentName}
            variant="dock"
            onSend={handleSend}
            onFocus={() => setChatOpen(true)}
            isSending={chatMutation.isPending}
          />
        </div>
      </footer>
    </div>
  )
}
