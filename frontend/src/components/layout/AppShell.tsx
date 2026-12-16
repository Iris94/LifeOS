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
 * Fixed dashboard shell: a full-width header row on top (logo left, Neuro
 * dialog right), then a middle row with the floating sidebar panel and the
 * scrolling content region side by side (same top and bottom edges, both
 * ending above the chat footer). Routing swaps just the content inside the
 * Outlet — the chrome never re-mounts or moves.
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
    <div className="relative flex h-dvh flex-col overflow-hidden font-sans text-(--text)">
      <DayGradient />
      <Suspense fallback={null}>
        <NeuralBackground />
      </Suspense>

      <AppHeader />

      {/* Middle row: sidebar and content panels share top/bottom edges and
          end above the chat footer. Only the main region scrolls; the inner
          column is full-height so PageContainer routes can use h-full with
          their own internal scroll. */}
      <div className={cn(CONTENT_CONTAINER_CLASS, 'relative z-10 flex min-h-0 flex-1 gap-4 pt-4')}>
        <div
          className={cn(
            'hidden shrink-0 md:block',
            collapsed ? 'lg:w-18' : 'lg:w-[232px]',
            'md:w-18',
          )}
        >
          <Sidebar groups={NAV_GROUPS} collapsed={collapsed} />
        </div>

        <main className="min-h-0 min-w-0 flex-1 [scrollbar-gutter:stable] overflow-y-auto">
          <div className="flex h-full flex-col pb-6">
            <Outlet />
          </div>
        </main>
      </div>

      {/* Chat footer: fixed space at the bottom, chat centred inside it. */}
      <footer className="relative z-10 shrink-0">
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
              suggestions={briefingQuery.data?.suggestions ?? DEFAULT_SUGGESTIONS}
              onSend={handleSend}
              isSending={chatMutation.isPending}
            />
          </div>
        </div>
      </footer>
    </div>
  )
}
