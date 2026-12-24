import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { Mic, MicOff, Send, Square, X } from 'lucide-react'

import { ChatBubble } from '@/components/chat/ChatBubble'
import { ChatComposer } from '@/components/chat/ChatComposer'
import { InlineError } from '@/components/feedback/InlineError'
import { Button } from '@/components/ui/button'
import { LAPTOP_QUERY, useMediaQuery } from '@/hooks/useMediaQuery'
import { useVoiceInput, type VoiceInputPhase } from '@/hooks/useVoiceInput'
import { apiPost } from '@/lib/api-client'
import { speak, stopSpeaking } from '@/lib/speech'
import { useUiStore } from '@/stores/ui-store'
import { AgentAvatar } from './AgentAvatar'

const NeuralBackground = lazy(() =>
  import('@/components/background/NeuralBackground').then((m) => ({
    default: m.NeuralBackground,
  })),
)

/** Thinner than behind the pages: the avatar stays the main thing. */
const NETWORK_DENSITY = 0.6

const VOICE_STATUS: Record<VoiceInputPhase, string> = {
  off: 'Microphone off',
  starting: 'Opening the microphone…',
  listening: 'Listening…',
  hearing: 'Hearing you…',
  transcribing: 'Writing down what you said…',
}

interface VoiceMessage {
  role: 'user' | 'assistant'
  text: string
}

/**
 * Hands-free voice conversation with Neuro, in English: a big avatar in the
 * exact centre, the transcript floating on the right, everything saved as a normal chat
 * session (its own conversation id). Listening pauses while Neuro
 * thinks or speaks. Typing always works as a fallback.
 */
function VoiceSession() {
  const setVoiceOpen = useUiStore((state) => state.setVoiceOpen)
  const speaking = useUiStore((state) => state.speaking)
  const isLaptop = useMediaQuery(LAPTOP_QUERY)
  const [messages, setMessages] = useState<VoiceMessage[]>([])
  const [thinking, setThinking] = useState(false)
  const [micOn, setMicOn] = useState(true)
  const conversationId = useRef(crypto.randomUUID()).current
  const mountedRef = useRef(true)
  const scrollRef = useRef<HTMLDivElement>(null)

  const send = useCallback(
    async (raw: string) => {
      const text = raw.trim()
      if (!text || !mountedRef.current) return
      setMessages((current) => [...current, { role: 'user', text }])
      setThinking(true)
      try {
        const data = await apiPost<
          { message: string; agent: string; conversation_id: string; voice: boolean },
          { reply: string }
        >('/api/chat', {
          message: text,
          agent: 'neuro',
          conversation_id: conversationId,
          voice: true,
        })
        if (!mountedRef.current) return
        setMessages((current) => [...current, { role: 'assistant', text: data.reply }])
        setThinking(false)
        void speak(data.reply)
      } catch (error) {
        if (!mountedRef.current) return
        setThinking(false)
        setMessages((current) => [
          ...current,
          {
            role: 'assistant',
            text: `I could not answer (${error instanceof Error ? error.message : 'connection failed'}).`,
          },
        ])
      }
    },
    [conversationId],
  )

  const voice = useVoiceInput({
    enabled: micOn,
    paused: speaking || thinking,
    onText: send,
    onFail: () => setMicOn(false),
  })

  // Never listen from a tab nobody is looking at.
  useEffect(() => {
    const onHide = () => {
      if (document.hidden) setMicOn(false)
    }
    document.addEventListener('visibilitychange', onHide)
    return () => document.removeEventListener('visibilitychange', onHide)
  }, [])

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      stopSpeaking()
    }
  }, [])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setVoiceOpen(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [setVoiceOpen])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight })
  }, [messages])

  const close = () => setVoiceOpen(false)
  const avatarState = speaking ? 'speaking' : thinking ? 'thinking' : 'idle'
  const status = speaking ? 'Speaking…' : thinking ? 'Thinking…' : VOICE_STATUS[voice.phase]

  return (
    <div
      role="dialog"
      aria-label="Voice chat with Neuro"
      className="bg-app-gradient text-text fixed inset-0 z-[80] flex flex-col overflow-hidden"
    >
      {/* Still while Neuro speaks, so it never moves together with his glow. */}
      {isLaptop && (
        <Suspense fallback={null}>
          <NeuralBackground density={NETWORK_DENSITY} paused={speaking} />
        </Suspense>
      )}
      <div className="laptop:px-8 relative flex items-center px-3 pt-5">
        <span className="cut-sm bg-gold font-heading text-on-gold px-2.5 py-[3px] text-[11px] font-semibold tracking-[0.22em]">
          NEURO
        </span>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="ml-auto shrink-0"
          aria-label="Close voice chat"
          onClick={close}
        >
          <X />
        </Button>
      </div>

      {/* From laptop up the avatar is the exact centre of the screen; the
          controls and the chat are placed around it and never move it. */}
      <div className="laptop:absolute laptop:top-1/2 laptop:left-1/2 laptop:-translate-1/2 flex flex-col items-center px-4">
        <AgentAvatar state={avatarState} className="laptop:size-[min(50vh,34vw,40rem)] size-44" />
        <div className="laptop:absolute laptop:top-full laptop:w-96 mt-3 text-center">
          <p aria-live="polite" className="min-h-6">
            {status}
          </p>
          {voice.error && <InlineError>{voice.error}</InlineError>}
        </div>
      </div>

      <div className="laptop:absolute laptop:bottom-8 laptop:left-1/2 laptop:-translate-x-1/2 laptop:mt-0 mt-3 flex justify-center gap-2.5">
        <Button
          type="button"
          variant={micOn ? 'primary' : 'secondary'}
          size="sm"
          onClick={() => setMicOn((value) => !value)}
        >
          {micOn ? <Mic aria-hidden="true" /> : <MicOff aria-hidden="true" />}
          {micOn ? 'Microphone on' : 'Microphone off'}
        </Button>
        {voice.phase === 'hearing' && (
          <Button type="button" variant="secondary" size="sm" onClick={voice.sendNow}>
            <Send aria-hidden="true" /> Send now
          </Button>
        )}
        {speaking && (
          <Button type="button" variant="secondary" size="sm" onClick={() => stopSpeaking()}>
            <Square aria-hidden="true" /> Stop voice
          </Button>
        )}
      </div>

      <div className="laptop:absolute laptop:top-20 laptop:right-8 laptop:bottom-8 laptop:w-[clamp(17rem,24vw,26rem)] laptop:p-0 flex min-h-0 flex-1 flex-col px-3 pt-4 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto">
          <div className="flex min-h-full flex-col justify-end gap-4 py-4">
            {messages.length === 0 && (
              <p className="text-text-muted text-sm">
                Speak English, or type below. A pause of about two seconds sends it. The
                conversation is saved like any other chat with Neuro.
              </p>
            )}
            {messages.map((message, index) => (
              <ChatBubble
                key={index}
                speaker={message.role === 'user' ? undefined : { slug: 'neuro', name: 'Neuro' }}
                className="max-w-[92%]"
              >
                {message.text}
              </ChatBubble>
            ))}
          </div>
        </div>
        <ChatComposer
          variant="page"
          placeholder="Or type here…"
          onSend={send}
          isSending={thinking}
        />
      </div>
    </div>
  )
}

/** Fullscreen voice layer; mounts a fresh session each time it opens. */
export function VoiceOverlay() {
  const open = useUiStore((state) => state.voiceOpen)
  if (!open) return null
  return <VoiceSession />
}
