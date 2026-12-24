import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Bot, X } from 'lucide-react'
import { Outlet } from 'react-router'
import { Button } from '@/components/ui/button'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { ChatComposer } from '@/components/chat/ChatComposer'
import { ChatOverlay } from '@/components/chat/ChatOverlay'
import { VoiceOverlay } from '@/components/agent/VoiceOverlay'
import { DayGradient } from '@/components/background/DayGradient'
// Decorative particles load as a separate chunk after the shell paints.
const NeuralBackground = lazy(() =>
  import('@/components/background/NeuralBackground').then((m) => ({
    default: m.NeuralBackground,
  })),
)
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { useQueryClient } from '@tanstack/react-query'
import { useFoodAnalysisWatcher } from '@/features/body/useFoodAnalysis'
import {
  refreshAfterChat,
  sendChatStream,
  useChatActionsQuery,
  useChatHistoryQuery,
  useConversationsQuery,
  useEventsCountQuery,
} from '@/features/dashboard/api'
import { useAgentsQuery } from '@/features/settings/api'
import { useCouncilQuery } from '@/features/council/api'
import { useAcceptProposalMutation, useRejectProposalMutation } from '@/features/briefing/api'
import { initialAnswer } from '@/features/finances/question'
import { LAPTOP_QUERY, useMediaQuery } from '@/hooks/useMediaQuery'
import { shownConversationId, useUiStore } from '@/stores/ui-store'
import { stripEmoji } from '@/lib/format'
import { AppHeader } from './AppHeader'
import { NAV_GROUPS } from './nav-config'
import { Sidebar } from './Sidebar'

/**
 * Short whole-message acceptance/rejection for a revised proposal:
 * "može", "prihvatam", "ok", "I accept it" … act as the Accept/Reject
 * buttons instead of going back to the agent as another revision
 * request (which looped forever). Diacritic-insensitive, exact match
 * on the normalised message only — anything longer is a real edit
 * request and still goes to the agent.
 */
function modifyDecisionFromText(text: string): 'accept' | 'reject' | null {
  const normalized = text
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .trim()
    .replace(/[.!?]+$/, '')
    .trim()
  const accept = new Set([
    'moze',
    'moze naravno',
    'naravno',
    'prihvatam',
    'prihvacam',
    'ok',
    'okay',
    'u redu',
    'u redu je',
    'slazem se',
    'potvrdjujem',
    'accept',
    'apply',
    'da',
  ])
  const reject = new Set([
    'ne',
    'odbijam',
    'odbacujem',
    'ne prihvatam',
    'ne prihvacam',
    'reject',
    'discard',
    'odustajem',
  ])
  if (accept.has(normalized)) return 'accept'
  if (reject.has(normalized)) return 'reject'
  return null
}

/**
 * Fixed dashboard shell. The side padding lives here, once, so the logo lines
 * up with the sidebar. One main column (header, sidebar and the routed
 * content, centred at max 1920px); Neuro's avatar hangs absolutely in
 * the header (see AppHeader). Only the content scrolls, and routing
 * swaps just the Outlet — the chrome never re-mounts or moves.
 */
export function AppShell() {
  const agentMessage = useUiStore((state) => state.agentMessage)
  const agentMessageAt = useUiStore((state) => state.agentMessageAt)
  const agentPending = useUiStore((state) => state.agentPendingAt !== null)
  const agentPendingLabel = useUiStore((state) => state.agentPendingLabel)
  const chatOpen = useUiStore((state) => state.chatOpen)
  const voiceOpen = useUiStore((state) => state.voiceOpen)
  const setChatOpen = useUiStore((state) => state.setChatOpen)
  const chatPending = useUiStore((state) => state.chatPending)
  const setChatPending = useUiStore((state) => state.setChatPending)
  const setChatPhase = useUiStore((state) => state.setChatPhase)
  const openConversation = useUiStore((state) => state.openConversation)
  const appendChatMessage = useUiStore((state) => state.appendChatMessage)
  const chatAgent = useUiStore((state) => state.chatAgent)
  const chatModify = useUiStore((state) => state.chatModify)
  const setChatModify = useUiStore((state) => state.setChatModify)
  const chatClarify = useUiStore((state) => state.chatClarify)
  const setChatClarify = useUiStore((state) => state.setChatClarify)
  const activeConversationId = useUiStore((state) => state.activeConversationId)
  const setActiveConversationId = useUiStore((state) => state.setActiveConversationId)
  const eventConversationId = useUiStore((state) => state.eventConversationId)
  const isBelowLaptop = !useMediaQuery(LAPTOP_QUERY)
  const queryClient = useQueryClient()
  const historyQuery = useChatHistoryQuery(
    chatAgent,
    eventConversationId ? null : activeConversationId, // an event chat is never stored
  )
  const conversationsQuery = useConversationsQuery(chatAgent)
  const chatActionsQuery = useChatActionsQuery(eventConversationId ?? activeConversationId)
  const agentsQuery = useAgentsQuery()
  const chatAgents =
    agentsQuery.data && agentsQuery.data.length > 0
      ? agentsQuery.data
      : [{ slug: 'neuro', name: 'Neuro', color_key: null } as const]
  const activeAgentName =
    chatAgents.find((agent) => agent.slug === chatAgent)?.name ??
    (chatAgent === 'neuro' ? 'Neuro' : chatAgent)
  const eventsCountQuery = useEventsCountQuery()
  const councilQuery = useCouncilQuery()
  const acceptProposalMutation = useAcceptProposalMutation()
  const rejectProposalMutation = useRejectProposalMutation()
  useFoodAnalysisWatcher()

  const footerRef = useRef<HTMLElement>(null)

  useEffect(() => {
    if (!chatOpen) return
    // Grace window right after opening: closing a dialog that opened the
    // chat (Overview → Modify with agent) returns focus to its opener
    // element outside the overlay, which must not read as "user left".
    const openedAt = Date.now()
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setChatOpen(false)
    }
    // Focus leaving both the footer composer and the overlay panel closes it.
    const onFocusIn = (event: FocusEvent) => {
      if (Date.now() - openedAt < 600) return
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

  // Event messages (food analysis, briefings) live only in the avatar
  // bubble (and, for chat turns, in the stored thread) — they never leak
  // into the session chat thread here.

  /** Accept/Reject the just-revised proposal from inside the chat. */
  const decideModifiedProposal = async (decision: 'accept' | 'reject') => {
    const ctx = useUiStore.getState().chatModify
    if (!ctx?.revised) return
    try {
      if (decision === 'accept') {
        const answer =
          ctx.kind === 'finance_question' ? initialAnswer(ctx.payload ?? {}) : undefined
        await acceptProposalMutation.mutateAsync({ id: ctx.proposalId, answer })
        appendChatMessage('agent', 'Accepted — the revised proposal is applied.', 'neuro')
      } else {
        await rejectProposalMutation.mutateAsync(ctx.proposalId)
        appendChatMessage('agent', 'Rejected — the proposal is discarded.', 'neuro')
      }
      setChatModify(null)
    } catch {
      appendChatMessage(
        'agent',
        'That did not go through — the revision is still waiting on the Overview.',
        'neuro',
      )
    }
  }

  const keepEditingModified = () => {
    const ctx = useUiStore.getState().chatModify
    if (ctx?.revised) setChatModify({ ...ctx, revised: false })
  }

  // Explicit steps, in order: user bubble appears, thinking stays until
  // the server answers successfully, then the reply replaces thinking.
  // Footer chat answers only ever go to the thread, never to the avatar.
  const handleSend = async (text: string) => {
    setDismissedAt(null)
    // The main chat always talks to Neuro; proposal revisions and entry
    // clarifications are delegated back to their owning agent server-side.
    const targetSlug = chatAgent
    const proposalId = chatModify?.proposalId ?? null
    const clarification =
      chatClarify !== null
        ? {
            question: chatClarify.question,
            title: chatClarify.title,
            agent_slug: chatClarify.agentSlug,
            context: {},
          }
        : null
    // Local turn id for the optimistic bubble; agent segments carry the
    // stored assistant id as their turnId so the merge drops them once
    // DB history for this turn lands (see ChatOverlay.mergeMessages).
    const localTurnId = `turn-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
    let conversationId: string
    if (eventConversationId && (chatModify || chatClarify)) {
      conversationId = eventConversationId
    } else {
      // The event is settled, so this is an ordinary message again.
      if (eventConversationId) openConversation(activeConversationId)
      conversationId = activeConversationId ?? crypto.randomUUID()
      setActiveConversationId(conversationId)
    }
    // The user may open another chat before the answer arrives; it must
    // not land there.
    const isShown = () => shownConversationId(useUiStore.getState()) === conversationId
    appendChatMessage('user', text, targetSlug, { turnId: localTurnId })
    setChatPending(true)
    // One immediate acknowledgement per delegated turn: Neuro says it
    // forwarded the work, agents run in the right panel, and the final
    // answer lands here when they finish. Presentation-only (dropped
    // from the thread once stored history for the turn arrives).
    let ackSent = false
    const maybeAck = () => {
      if (ackSent) return
      ackSent = true
      appendChatMessage(
        'agent',
        'Forwarded to the agents — they are working in the panel on the right. I will confirm here when they finish.',
        'neuro',
        { turnId: localTurnId },
      )
    }
    try {
      // Revised proposal waiting: a short natural acceptance/rejection
      // ("može", "prihvatam") IS the decision — apply it here instead
      // of sending it back to the agent as another revision request.
      if (chatModify?.revised) {
        const decision = modifyDecisionFromText(text)
        if (decision) {
          await decideModifiedProposal(decision)
          return
        }
      }
      const response = await sendChatStream(
        {
          message: text,
          agent: targetSlug,
          conversation_id: conversationId,
          proposal_id: proposalId,
          clarification,
        },
        (event) => {
          if (event.type === 'routed' || event.type === 'progress') maybeAck()
          // Visible phases while the turn runs: who is being contacted,
          // then that they are done and Neuro is answering.
          if (event.type === 'routed' && event.agent_name) {
            setChatPhase({
              agent: event.agent ?? 'neuro',
              label: `Contacting ${event.agent_name}`,
            })
          } else if (event.type === 'subagent_summary' && event.agent_name) {
            setChatPhase({
              agent: event.agent ?? 'neuro',
              label: `${event.agent_name} summarised — Neuro is answering`,
              summary: event.text?.trim() ? event.text : undefined,
            })
          } else if (event.type === 'progress' && event.label) {
            setChatPhase({ agent: event.agent ?? 'neuro', label: event.label })
          } else if (event.type === 'delegation_failed') {
            setChatPhase(null)
          }
        },
      )
      refreshAfterChat(queryClient)
      if (!isShown()) return
      const storedTurnId = response.assistant_message_id ?? localTurnId
      // Only Neuro's answer segment joins the thread. The question and
      // worker-summary segments are presentation for the agents panel
      // (already shown live via chatPhase) — repeating the worker's
      // words as a bubble here would duplicate them in the main chat.
      const answerSegments = (response.segments ?? []).filter(
        (segment) => segment.kind === 'answer',
      )
      if (answerSegments.length > 0) {
        for (const segment of answerSegments) {
          appendChatMessage('agent', segment.text, segment.agent, {
            id: response.assistant_message_id ?? undefined,
            turnId: storedTurnId,
          })
        }
      } else {
        appendChatMessage('agent', response.reply || 'I have no answer for that.', response.agent, {
          id: response.assistant_message_id ?? undefined,
          turnId: storedTurnId,
        })
      }
      if (proposalId) {
        // Revision done: keep the context and switch the banner to the
        // Accept/Reject decision instead of dropping back to the Overview.
        if (chatModify) {
          setChatModify({ ...chatModify, revised: true })
          appendChatMessage(
            'agent',
            'Revision ready above — accept to apply it, reject to discard it, or tell me more changes.',
            'neuro',
            { turnId: storedTurnId },
          )
        }
      }
      if (clarification) setChatClarify(null)
    } catch (error) {
      // No error-bubble stacking on retries: one notice per failure
      // streak (the composer restores the text either way).
      const errorText = 'I could not answer. Your message is back in the chat box, try again.'
      const last = useUiStore.getState().chatMessages.at(-1)
      if (isShown() && last?.text !== errorText) {
        appendChatMessage('agent', errorText, targetSlug)
      }
      throw error // ChatComposer keeps the typed text.
    } finally {
      setChatPending(false)
      setChatPhase(null)
    }
  }

  const showToast =
    isBelowLaptop &&
    !chatOpen &&
    !agentPending &&
    agentMessage !== null &&
    dismissedAt !== agentMessageAt

  return (
    <div className="text-text laptop:px-8 relative flex h-dvh gap-4 overflow-hidden px-4 font-sans">
      <DayGradient />
      {/* Mobile performance: the animated particle canvas is the single
          biggest frame cost on phones — below laptop the static
          gradient alone carries the background. The voice layer covers it
          completely and has a network of its own, so only one ever runs. */}
      {!isBelowLaptop && !voiceOpen && (
        <Suspense fallback={null}>
          <NeuralBackground />
        </Suspense>
      )}

      {/* Main column takes the full width; Neuro's header avatar is
          absolutely positioned inside AppHeader (experiment — the old
          fixed AgentColumn is kept in the codebase for a one-line revert). */}
      <div className="flex min-w-0 flex-1 flex-col">
        <AppHeader />

        {/* Middle row: sidebar on the left, routed content next to it. Both
            run down to the bottom edge; only the content scrolls. */}
        <div className="laptop:gap-3 laptop:pt-3 desktop:gap-4 desktop:pt-4 relative z-10 flex min-h-0 flex-1 gap-4 pt-4">
          <div className="laptop:block hidden shrink-0 pb-4">
            <Sidebar
              groups={NAV_GROUPS}
              overviewBadge={eventsCountQuery.data?.count ?? 0}
              councilBadge={councilQuery.data && !councilQuery.data.viewed_at ? 1 : 0}
              className="w-[clamp(10.5rem,9.1vw,14.5rem)]"
            />
          </div>

          <div className="relative flex min-h-0 min-w-0 flex-1 flex-col">
            <main className="laptop:pb-0 min-h-0 flex-1 overflow-y-auto pb-24">
              <div className="mx-auto grid h-full w-full max-w-[1920px] grid-cols-12 gap-4 pb-4">
                <Outlet />
              </div>
            </main>
          </div>
        </div>
      </div>

      {/* Fullscreen themed chat layer (fixed, root level): covers the
          whole viewport; footer (z-60) stays visible above it. */}
      <ChatOverlay
        open={chatOpen}
        onClose={() => setChatOpen(false)}
        history={historyQuery.data ?? []}
        conversations={conversationsQuery.data ?? []}
        pendingActions={chatActionsQuery.data ?? []}
        activeConversationId={eventConversationId ? null : activeConversationId}
        onNewChat={() => openConversation(null)}
        onSelectConversation={openConversation}
        onAcceptModified={() => void decideModifiedProposal('accept')}
        onRejectModified={() => void decideModifiedProposal('reject')}
        onKeepEditingModified={keepEditingModified}
        agents={chatAgents.map((agent) => ({
          slug: agent.slug,
          name: agent.name,
          color_key: agent.color_key ?? null,
          domain: 'domain' in agent ? (agent.domain ?? null) : null,
        }))}
      />

      {/* Voice layer: fullscreen, above the chat layer; its transcript is
          saved as its own Neuro chat session. */}
      <VoiceOverlay />

      {/* Chat: docked under the content on phones/tablets, floating over
        it on desktop so the content keeps the full height. Only the
        composer itself takes pointer events there. */}
      <footer
        ref={footerRef}
        className="laptop:bottom-8 laptop:pb-0 pointer-events-none fixed inset-x-0 bottom-0 z-[60] px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))]"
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
            isSending={chatPending}
          />
        </div>
      </footer>
    </div>
  )
}
