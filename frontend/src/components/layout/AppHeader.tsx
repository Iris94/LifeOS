import { useState } from 'react'
import { BrainCircuit } from 'lucide-react'
import { Skeleton } from '@/components/ui/skeleton'
import { AgentAvatar, type AgentAvatarState } from '@/components/agent/AgentAvatar'
import { AgentSpeech } from '@/components/agent/AgentSpeech'
import { useBriefingQuery } from '@/features/dashboard/api'
import { useDayPhase } from '@/hooks/useDayPhase'
import { formatLongDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useUiStore } from '@/stores/ui-store'
import { MobileNav } from './MobileNav'
import { CONTENT_CONTAINER_CLASS } from './container'
import { NAV_GROUPS } from './nav-config'

/**
 * Fixed header inside the same centered max-width container as the main
 * region. On desktop it contains only the Neuro block (speech text + avatar);
 * below lg it shows the logo/date (and the greeting line on mobile).
 */
export function AppHeader() {
  const { greeting, now } = useDayPhase()
  const briefingQuery = useBriefingQuery()
  const agentMessage = useUiStore((state) => state.agentMessage)
  const [isSpeaking, setIsSpeaking] = useState(false)

  const message = agentMessage ?? briefingQuery.data?.message ?? ''
  const avatarState: AgentAvatarState = briefingQuery.isPending
    ? 'thinking'
    : isSpeaking
      ? 'speaking'
      : 'idle'

  return (
    <header className="relative z-10 shrink-0">
      <div className={cn(CONTENT_CONTAINER_CLASS, 'flex items-center gap-4 pt-4')}>
        {/* Logo/date: mobile and tablet only (desktop header is Neuro-only). */}
        <div className="flex items-center gap-3 lg:hidden">
          <MobileNav groups={NAV_GROUPS} />
          <div className="flex items-center gap-3">
            <div
              aria-hidden="true"
              className="flex size-11 items-center justify-center rounded-[14px] border border-(--glass-border) bg-(--glass-bg-strong) text-(--accent)"
            >
              <BrainCircuit className="size-6" />
            </div>
            <div>
              <p className="text-lg leading-tight font-bold text-(--text)">Life OS</p>
              <p className="text-[13px] leading-tight text-(--text-faint)">{formatLongDate(now)}</p>
              <p className="mt-0.5 text-sm text-(--text-muted) md:hidden">{greeting}.</p>
            </div>
          </div>
        </div>

        {/* Neuro block (desktop): text wrapper grows with the text, then wraps. */}
        <div className="ml-auto hidden min-w-0 items-center gap-4 lg:flex">
          <div className="max-w-[620px] min-w-0">
            {briefingQuery.isPending && !agentMessage ? (
              <div className="w-80 max-w-full" aria-busy="true">
                <Skeleton className="ml-auto h-4 w-32 bg-(--glass-bg)" />
                <Skeleton className="mt-2 ml-auto h-4 w-72 bg-(--glass-bg)" />
              </div>
            ) : (
              <AgentSpeech
                title={`${greeting}.`}
                message={message}
                onTypingChange={setIsSpeaking}
              />
            )}
          </div>
          <AgentAvatar state={avatarState} />
        </div>
      </div>
    </header>
  )
}
