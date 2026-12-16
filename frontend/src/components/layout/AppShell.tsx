import { lazy, Suspense, useState } from 'react'
import { Bot, X } from 'lucide-react'
import { Outlet, useLocation } from 'react-router'
import { Button } from '@/components/ui/button'
import { ChatComposer } from '@/components/chat/ChatComposer'
import { DayGradient } from '@/components/background/DayGradient'
// Decorative particles load as a separate chunk after the shell paints.
const NeuralBackground = lazy(() =>
  import('@/components/background/NeuralBackground').then((m) => ({
    default: m.NeuralBackground,
  })),
)
import { useBriefingQuery, useChatMutation } from '@/features/dashboard/api'
import { useMediaQuery } from '@/hooks/useMediaQuery'
import { useUiStore } from '@/stores/ui-store'
import { stripEmoji } from '@/lib/format'
import { cn } from '@/lib/utils'
import { AppHeader } from './AppHeader'
import { CONTENT_CONTAINER_CLASS } from './container'
import { NAV_GROUPS } from './nav-config'
import { Sidebar } from './Sidebar'

const DEFAULT_SUGGESTIONS = ['Weekly spending', 'Plan tomorrow', 'Review leads']

/**
 * Fixed dashboard shell: the sidebar spans the full viewport height on the
 * left, while header and chat footer stay put. Only the center main region
 * scrolls, and routing swaps just the content inside it (Outlet) — the
 * chrome never re-mounts or moves.
 */
export function AppShell() {
  const agentMessage = useUiStore((state) => state.agentMessage)
  const agentMessageAt = useUiStore((state) => state.agentMessageAt)
  const setAgentMessage = useUiStore((state) => state.setAgentMessage)
  const isDesktop = useMediaQuery('(min-width: 1024px)')
  const isBelowDesktop = useMediaQuery('(max-width: 1023px)')
  const briefingQuery = useBriefingQuery()
  const chatMutation = useChatMutation()
  const { pathname } = useLocation()
  const [dismissedAt, setDismissedAt] = useState<number | null>(null)

  // Icon-only below lg; full sidebar on desktop (no manual collapse toggle).
  const collapsed = !isDesktop

  const handleSend = async (text: string) => {
    const response = await chatMutation.mutateAsync({ message: text, currentRoute: pathname })
    setDismissedAt(null)
    setAgentMessage(response.reply)
  }

  const showToast = isBelowDesktop && agentMessage !== null && dismissedAt !== agentMessageAt

  return (
    <div className="relative flex h-dvh overflow-hidden font-sans text-(--text)">
      <DayGradient />
      <Suspense fallback={null}>
        <NeuralBackground />
      </Suspense>

      {/* Sidebar: floating HUD panel offset from the viewport edges. */}
      <div
        className={cn(
          'relative z-10 hidden shrink-0 md:m-4 md:block md:h-[calc(100dvh-2rem)]',
          collapsed ? 'lg:w-18' : 'lg:w-[232px]',
          'md:w-18',
        )}
      >
        <Sidebar groups={NAV_GROUPS} collapsed={collapsed} />
      </div>

      <div className="relative z-10 flex h-full min-w-0 flex-1 flex-col">
        <AppHeader />

        {/* Center region: takes the remaining space and scrolls on its own.
            The inner column is full-height so PageContainer routes can
            use h-full with their own internal scroll. */}
        <main className="min-h-0 flex-1 [scrollbar-gutter:stable] overflow-y-auto">
          <div className={cn(CONTENT_CONTAINER_CLASS, 'flex h-full flex-col pt-5 pb-6')}>
            <Outlet />
          </div>
        </main>

        {/* Chat footer: fixed space at the bottom, chat centred inside it. */}
        <footer className="shrink-0">
          <div
            className={cn(
              CONTENT_CONTAINER_CLASS,
              'pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]',
            )}
          >
            <div className="mx-auto w-full max-w-[680px]">
              {showToast && agentMessage && (
                <div
                  role="status"
                  className="mb-2.5 flex items-start gap-2.5 rounded-[12px] border border-(--edge) bg-(--surface-pop) p-3.5 text-sm text-(--text) shadow-[var(--highlight),var(--shadow-pop)]"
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
                    className="shrink-0"
                    onClick={() => setDismissedAt(agentMessageAt)}
                  >
                    <X />
                  </Button>
                </div>
              )}
              <ChatComposer
                agentName="Neuro"
                variant="dock"
                suggestions={briefingQuery.data?.suggestions ?? DEFAULT_SUGGESTIONS}
                onSend={handleSend}
                isSending={chatMutation.isPending}
              />
            </div>
          </div>
        </footer>
      </div>
    </div>
  )
}
