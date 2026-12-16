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
import { useChatMutation } from '@/features/dashboard/api'
import { useMediaQuery } from '@/hooks/useMediaQuery'
import { useUiStore } from '@/stores/ui-store'
import { stripEmoji } from '@/lib/format'
import { cn } from '@/lib/utils'
import { AppHeader } from './AppHeader'
import { CONTENT_CONTAINER_CLASS } from './container'
import { NAV_GROUPS } from './nav-config'
import { Sidebar } from './Sidebar'

/**
 * Fixed dashboard shell: a full-width header row on top (logo left, Neuro
 * dialog right, transparent background), then a middle row where the
 * floating sidebar panel sticks to the left edge (outside the centered
 * content container) and the routed content sits in a centered
 * max-width 1920px, 12-column grid. Only the main region scrolls, and
 * routing swaps just the content inside the Outlet — the chrome never
 * re-mounts or moves.
 */
export function AppShell() {
  const agentMessage = useUiStore((state) => state.agentMessage)
  const agentMessageAt = useUiStore((state) => state.agentMessageAt)
  const setAgentMessage = useUiStore((state) => state.setAgentMessage)
  const isDesktop = useMediaQuery('(min-width: 1024px)')
  const isBelowDesktop = useMediaQuery('(max-width: 1023px)')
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

      {/* Middle row: sidebar pinned to the left edge (outside the centered
          content container), routed content in the max-width 12-column grid
          next to it. Both end above the chat footer; only main scrolls. */}
      <div className="relative z-10 flex min-h-0 flex-1 gap-4 pt-4">
        <div className="hidden shrink-0 pl-4 sm:pl-6 md:block lg:pl-8">
          <Sidebar
            groups={NAV_GROUPS}
            collapsed={collapsed}
            className={collapsed ? 'md:w-18' : 'md:w-18 lg:w-[232px]'}
          />
        </div>

        <main className="min-h-0 min-w-0 flex-1 [scrollbar-gutter:stable] overflow-y-auto">
          <div
            className={cn(
              CONTENT_CONTAINER_CLASS,
              'grid h-full grid-cols-12 gap-4 pt-1 pb-6',
            )}
          >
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
            <ChatComposer agentName="Neuro" variant="dock" onSend={handleSend} isSending={chatMutation.isPending} />
          </div>
        </div>
      </footer>
    </div>
  )
}
