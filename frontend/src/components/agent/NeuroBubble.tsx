import { useEffect, useMemo } from 'react'
import { useLocation } from 'react-router'
import { AgentInfoLink } from '@/components/agent/AgentInfoLink'
import { useBriefingQuery } from '@/features/dashboard/api'
import { useDayPhase } from '@/hooks/useDayPhase'
import { LAPTOP_QUERY, useMediaQuery } from '@/hooks/useMediaQuery'
import { formatTime } from '@/lib/format'
import { speak } from '@/lib/speech'
import { useUiStore } from '@/stores/ui-store'

/** Greeting phase of day (independent of the day/night theme phase). */
function greetingPhase(date: Date): { key: string; greeting: string } {
  const hour = date.getHours()
  const dayKey = (d: Date) =>
    `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  if (hour >= 6 && hour < 12) return { key: `${dayKey(date)}:morning`, greeting: 'Good morning' }
  if (hour >= 12 && hour < 18)
    return { key: `${dayKey(date)}:afternoon`, greeting: 'Good afternoon' }
  if (hour >= 18 && hour < 22) return { key: `${dayKey(date)}:evening`, greeting: 'Good evening' }
  const nightDate =
    hour < 6 ? new Date(date.getFullYear(), date.getMonth(), date.getDate() - 1) : date
  return { key: `${dayKey(nightDate)}:night`, greeting: 'Good night' }
}

/** First N sentences of a briefing message (bullets count by sentence). */
function firstSentences(text: string, count: number): string {
  const matches = text.match(/[^.!?\n]+[.!?]+/g)
  if (!matches) return text.slice(0, 240)
  return matches.slice(0, count).join(' ').trim()
}

function bubbleSeen(key: string): boolean {
  try {
    return window.localStorage.getItem(`lifeos-neuro-bubble:${key}`) === '1'
  } catch {
    return false
  }
}

function markBubbleSeen(key: string) {
  try {
    window.localStorage.setItem(`lifeos-neuro-bubble:${key}`, '1')
  } catch {
    // Storage unavailable: bubble may repeat next load, never breaks UI.
  }
}

/**
 * Neuro's avatar with its message bubble, shared by the desktop agent
 * column and the mobile header. The briefing bubble shows once per
 * greeting phase of day: greeting plus at most three sentences when
 * there is something new, greeting alone when there is nothing new.
 * The Overview prints the same summary, so from laptop up there it is
 * only spoken (the bubble appears only to offer Play when the browser
 * blocks the sound). Below laptop the text stays readable instead:
 * the briefing shows on the Overview too and on every launch (the
 * once-per-phase seen flag is ignored, since autoplay speech is
 * blocked there and a 12 s bubble is easily missed), tapping the
 * avatar toggles the bubble, and voice chat is a button inside it.
 * A live chat reply (store agentMessage) always shows. While the
 * chat overlay is open the bubble stays quiet (replies live in the
 * thread).
 */
export function NeuroBubble({ avatarClassName }: { avatarClassName?: string }) {
  const chatOpen = useUiStore((state) => state.chatOpen)
  const { now } = useDayPhase()
  const briefingQuery = useBriefingQuery()
  const agentMessage = useUiStore((state) => state.agentMessage)
  const agentMessageAt = useUiStore((state) => state.agentMessageAt)
  const agentPendingAt = useUiStore((state) => state.agentPendingAt)
  const agentPendingLabel = useUiStore((state) => state.agentPendingLabel)
  const voiceOpen = useUiStore((state) => state.voiceOpen)
  const setVoiceOpen = useUiStore((state) => state.setVoiceOpen)
  const voiceSpeaking = useUiStore((state) => state.speaking)
  const blockedSpeech = useUiStore((state) => state.blockedSpeech)
  const isBelowLaptop = !useMediaQuery(LAPTOP_QUERY)

  const phase = greetingPhase(now)
  const isOverview = useLocation().pathname === '/'
  // Read once per phase, before the effect below marks it as seen, so a tab
  // left open gets the next phase's briefing too.
  const { heard } = useMemo(() => ({ heard: bubbleSeen(phase.key) }), [phase.key])
  const ready = !briefingQuery.isPending
  const briefingText =
    briefingQuery.data && !briefingQuery.data.message.startsWith('No new domain recommendations')
      ? firstSentences(briefingQuery.data.message, 3)
      : ''
  // From laptop up the seen flag and the Overview summary suppress the
  // bubble; below laptop neither does (see the component comment).
  const briefingSuppressed = !ready || (!isBelowLaptop && (heard || isOverview))
  const briefingMessage = briefingSuppressed ? '' : briefingText || phase.greeting

  // Speak the briefing once per greeting phase, in Ryan's British voice
  // (server-generated, browser fallback inside lib/speech). It waits for the
  // briefing, otherwise only the greeting would be spoken.
  useEffect(() => {
    if (!ready || heard || chatOpen || voiceOpen) return
    const key = `voice-briefing:${phase.key}`
    try {
      if (window.sessionStorage.getItem(key)) return
      window.sessionStorage.setItem(key, '1')
    } catch {
      return
    }
    markBubbleSeen(phase.key)
    void speak(briefingText ? `${phase.greeting}. ${briefingText}` : phase.greeting)
  }, [ready, heard, briefingText, phase.key, phase.greeting, chatOpen, voiceOpen])

  if (chatOpen || voiceOpen) return null

  return (
    <AgentInfoLink
      avatarClassName={avatarClassName}
      pendingId={agentPendingAt}
      pendingLabel={agentPendingLabel ?? undefined}
      messageId={agentMessageAt ?? briefingQuery.data?.generatedAt ?? `phase:${phase.key}`}
      title={agentMessage || !briefingText ? '' : phase.greeting}
      message={
        agentMessage ??
        (briefingMessage ||
          (blockedSpeech
            ? briefingText
              ? `${phase.greeting}. ${briefingText}`
              : `${phase.greeting}.`
            : ''))
      }
      timeLabel={formatTime(now)}
      state={voiceSpeaking ? 'speaking' : briefingQuery.isPending ? 'thinking' : 'idle'}
      onAvatarClick={isBelowLaptop ? undefined : () => setVoiceOpen(true)}
      onVoiceChat={isBelowLaptop ? () => setVoiceOpen(true) : undefined}
      onPlay={
        blockedSpeech && !agentMessage
          ? () => void speak(blockedSpeech)
          : isBelowLaptop && !agentMessage && briefingText
            ? () => void speak(`${phase.greeting}. ${briefingText}`)
            : undefined
      }
    />
  )
}
