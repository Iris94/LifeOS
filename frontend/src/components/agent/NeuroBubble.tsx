import { useEffect } from 'react'
import { AgentInfoLink } from '@/components/agent/AgentInfoLink'
import { useBriefingQuery } from '@/features/dashboard/api'
import { useDayPhase } from '@/hooks/useDayPhase'
import { LAPTOP_QUERY, useMediaQuery } from '@/hooks/useMediaQuery'
import { formatTime } from '@/lib/format'
import { speak, stopSpeaking } from '@/lib/speech'
import { useUiStore } from '@/stores/ui-store'

const VOICE_FLAG_PREFIX = 'lifeos-neuro-voice:'
const BUBBLE_FLAG_PREFIX = 'lifeos-neuro-bubble:'

/** Greeting for the current hour of day (independent of the day/night theme phase). */
function greetingFor(date: Date): string {
  const hour = date.getHours()
  if (hour >= 6 && hour < 12) return 'Good morning'
  if (hour >= 12 && hour < 18) return 'Good afternoon'
  if (hour >= 18 && hour < 22) return 'Good evening'
  return 'Good night'
}

/** First N sentences of a briefing message (bullets count by sentence). */
function firstSentences(text: string, count: number): string {
  const matches = text.match(/[^.!?\n]+[.!?]+/g)
  if (!matches) return text.slice(0, 240)
  return matches.slice(0, count).join(' ').trim()
}

/**
 * Drop voice/bubble flags whose briefing version is older than the
 * retention window, so localStorage does not grow one key per day
 * forever. Unparseable keys are left alone.
 */
function pruneOldBriefingFlags() {
  try {
    const cutoff = Date.now() - 3 * 24 * 60 * 60 * 1000
    for (const prefix of [VOICE_FLAG_PREFIX, BUBBLE_FLAG_PREFIX]) {
      for (let i = window.localStorage.length - 1; i >= 0; i -= 1) {
        const key = window.localStorage.key(i)
        if (!key?.startsWith(prefix)) continue
        const at = Date.parse(key.slice(prefix.length))
        if (Number.isFinite(at) && at < cutoff) window.localStorage.removeItem(key)
      }
    }
  } catch {
    // Storage unavailable: pruning is best-effort only.
  }
}

/**
 * Neuro's avatar with its message bubble, shared by the desktop header
 * and the mobile header. One contract for the daily briefing:
 *
 * - The briefing exists once per day on the server; `generatedAt` is its
 *   version (the row's `updated_at`). A new version (new reports arrived
 *   later the same day) is a new message: it opens once and is spoken
 *   once. The same version never reopens or re-speaks — not on reload,
 *   not in another tab, not in a later greeting phase.
 * - No news (`briefingText` empty) means no bubble and no audio at all:
 *   the header already carries the greeting.
 * - From laptop up the briefing is spoken automatically, once per
 *   version (Ryan's server voice, browser fallback inside lib/speech;
 *   the flag is set on the first attempt — if the browser still blocks
 *   the sound, `blockedSpeech` leaves a Play button instead). Below
 *   laptop there is no briefing audio, text only.
 * - Closing the bubble (X, auto-close, core toggle) stops the voice,
 *   and so does opening the chat or voice overlay. A dismissed version
 *   stays dismissed across loads (`dismissStorageKey`); tapping the
 *   avatar reopens it manually on phones.
 * - A live chat reply (store agentMessage) always shows and is never
 *   gated by the briefing flags.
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

  const greeting = greetingFor(now)
  const version = briefingQuery.data?.generatedAt ?? ''
  const ready = !briefingQuery.isPending
  const briefingText =
    briefingQuery.data && !briefingQuery.data.message.startsWith('No new domain recommendations')
      ? firstSentences(briefingQuery.data.message, 3)
      : ''

  // Opening the chat or the voice layer silences a playing briefing.
  useEffect(() => {
    if (chatOpen || voiceOpen) stopSpeaking()
  }, [chatOpen, voiceOpen])

  // Speak the briefing once per version, from laptop up only. The flag
  // is read fresh here (never memoized) and set on the first attempt,
  // before playback, so reloads, other tabs and later phases of the
  // day stay silent for this version.
  useEffect(() => {
    if (isBelowLaptop || !ready || !briefingText || !version || chatOpen || voiceOpen) return
    const key = `${VOICE_FLAG_PREFIX}${version}`
    try {
      if (window.localStorage.getItem(key) === '1') return
      window.localStorage.setItem(key, '1')
    } catch {
      return
    }
    pruneOldBriefingFlags()
    void speak(`${greeting}. ${briefingText}`)
  }, [isBelowLaptop, ready, briefingText, version, greeting, chatOpen, voiceOpen])

  if (chatOpen || voiceOpen) return null

  return (
    <AgentInfoLink
      avatarClassName={avatarClassName}
      pendingId={agentPendingAt}
      pendingLabel={agentPendingLabel ?? undefined}
      messageId={agentMessageAt ?? (version || 'briefing')}
      dismissStorageKey={agentMessage || !version ? undefined : `${BUBBLE_FLAG_PREFIX}${version}`}
      title={agentMessage || !briefingText ? '' : greeting}
      message={agentMessage ?? briefingText}
      timeLabel={formatTime(now)}
      state={voiceSpeaking ? 'speaking' : briefingQuery.isPending ? 'thinking' : 'idle'}
      onAvatarClick={isBelowLaptop ? undefined : () => setVoiceOpen(true)}
      onVoiceChat={isBelowLaptop ? () => setVoiceOpen(true) : undefined}
      onPlay={
        blockedSpeech && !agentMessage && !isBelowLaptop
          ? () => void speak(blockedSpeech)
          : undefined
      }
    />
  )
}
