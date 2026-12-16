import { lazy, Suspense, useState } from 'react'
import { Bot, X } from 'lucide-react'
import { Outlet, useLocation } from 'react-router'
import { Button } from '@/components/ui/button'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { ChatComposer } from '@/components/chat/ChatComposer'
import { DayGradient } from '@/components/background/DayGradient'
// Decorative particles load as a separate chunk after the shell paints.
const NeuralBackground = lazy(() =>
  import('@/components/background/NeuralBackground').then((m) => ({
    default: m.NeuralBackground,
  })),
)
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { useFoodAnalysisWatcher } from '@/features/body/useFoodAnalysis'
import { useChatMutation } from '@/features/dashboard/api'
import { useMediaQuery } from '@/hooks/useMediaQuery'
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
  const beginAgentReply = useUiStore((state) => state.beginAgentReply)
  const setAgentMessage = useUiStore((state) => state.setAgentMessage)
  const isDesktop = useMediaQuery('(min-width: 1024px)')
  const isBelowDesktop = useMediaQuery('(max-width: 1023px)')
  const chatMutation = useChatMutation()
  const { pathname } = useLocation()
  useFoodAnalysisWatcher()
  const [dismissedAt, setDismissedAt] = useState<number | null>(null)

  // Icon-only below lg; full sidebar on desktop (no manual collapse toggle).
  const collapsed = !isDesktop

  const handleSend = async (text: string) => {
    setDismissedAt(null)
    beginAgentReply()
    try {
      const response = await chatMutation.mutateAsync({ message: text, currentRoute: pathname })
      setAgentMessage(response.reply || 'I have no answer for that.')
    } catch (error) {
      setAgentMessage('I could not answer. Your message is still in the chat box, try again.')
      throw error // ChatComposer keeps the typed text.
    }
  }

  const showToast =
    isBelowDesktop && !agentPending && agentMessage !== null && dismissedAt !== agentMessageAt

  return (
    <div className="relative flex h-dvh gap-4 overflow-hidden px-4 font-sans text-(--text) sm:px-6 lg:px-8">
      <DayGradient />
      <Suspense fallback={null}>
        <NeuralBackground />
      </Suspense>

      {/* Main column: takes everything next to the fixed-width agent column. */}
      <div className="flex min-w-0 flex-1 flex-col">
        <AppHeader />

        {/* Middle row: sidebar on the left, routed content next to it. Both
            run down to the bottom edge; only the content scrolls. */}
        <div className="relative z-10 flex min-h-0 flex-1 gap-4 pt-4 lg:gap-3 lg:pt-3 min-[100rem]:gap-4 min-[100rem]:pt-4">
          <div className="hidden shrink-0 pb-4 md:block">
            <Sidebar
              groups={NAV_GROUPS}
              collapsed={collapsed}
              className={collapsed ? 'w-18' : 'w-[clamp(10.5rem,9.1vw,14.5rem)]'}
            />
          </div>

          <div className="relative flex min-h-0 min-w-0 flex-1 flex-col">
            <main className="min-h-0 flex-1 overflow-y-auto">
              <div className="mx-auto grid h-full w-full max-w-[1920px] grid-cols-12 gap-4 pb-4">
                <Outlet />
              </div>
            </main>

            {/* Chat: docked under the content on phones/tablets, floating over
                it on desktop so the content keeps the full height. Only the
                composer itself takes pointer events there. */}
            <footer className="shrink-0 pb-[max(0.75rem,env(safe-area-inset-bottom))] lg:pointer-events-none lg:absolute lg:inset-x-0 lg:bottom-8 lg:z-10 lg:px-4 lg:pb-0">
              <div className="mx-auto w-full max-w-[680px] lg:pointer-events-auto">
                {isBelowDesktop && agentPending && (
                <GlassPanel variant="pop" padding="none" className="mb-2.5 px-3.5 py-2">
                  <CoreLoader variant="inline" size={40} label={agentPendingLabel ?? 'Neuro is thinking'} />
                </GlassPanel>
              )}
              {showToast && agentMessage && (
                  <div
                    role="status"
                    className="mb-2.5 flex items-start gap-2.5 rounded-[12px] border border-(--edge) bg-origin-border bg-(image:--surface-pop) p-3.5 text-sm text-(--text) shadow-[var(--highlight),var(--shadow-pop)]"
                  >
                    <Bot className="mt-0.5 size-4 shrink-0 text-(--gold-text)" aria-hidden="true" />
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
                  agentName="Neuro"
                  variant="dock"
                  onSend={handleSend}
                  isSending={chatMutation.isPending}
                />
              </div>
            </footer>
          </div>
        </div>
      </div>

      <AgentColumn />
    </div>
  )
}
