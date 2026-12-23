import { useCallback, useEffect, useRef, useState } from 'react'
import { Mic, MicOff, Send, Square, X } from 'lucide-react'

import { CoreLoader } from '@/components/feedback/CoreLoader'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useVoiceInput } from '@/hooks/useVoiceInput'
import { apiPost } from '@/lib/api-client'
import { speak, stopSpeaking } from '@/lib/speech'
import { useUiStore } from '@/stores/ui-store'
import { AgentAvatar } from './AgentAvatar'

interface VoiceMessage {
  role: 'user' | 'assistant'
  text: string
}

/**
 * Hands-free voice conversation with Neuro: a big avatar in the centre,
 * live transcript to the side, everything saved as a normal chat
 * session (its own conversation id). Listening pauses while Neuro
 * thinks or speaks. Typing always works as a fallback.
 */
function VoiceSession() {
  const setVoiceOpen = useUiStore((state) => state.setVoiceOpen)
  const speaking = useUiStore((state) => state.speaking)
  const [messages, setMessages] = useState<VoiceMessage[]>([])
  const [thinking, setThinking] = useState(false)
  const [micOn, setMicOn] = useState(true)
  const [lang, setLang] = useState<'bs-BA' | 'en-GB'>('bs-BA')
  const [typed, setTyped] = useState('')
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

  const voice = useVoiceInput({ lang, onSend: send, paused: speaking || thinking })
  const voiceStart = voice.start
  const voiceStop = voice.stop

  useEffect(() => {
    mountedRef.current = true
    if (voice.supported) voiceStart()
    return () => {
      mountedRef.current = false
      voiceStop()
      stopSpeaking()
    }
    // Mount once per session: start/stop are stable callbacks by design.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (micOn) voiceStart()
    else voiceStop()
    // voiceStart/voiceStop identity follows the hook callbacks.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [micOn])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setVoiceOpen(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [setVoiceOpen])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight })
  }, [messages, voice.interim])

  const close = () => setVoiceOpen(false)
  const avatarState = speaking ? 'speaking' : thinking ? 'thinking' : 'idle'
  const status = speaking
    ? 'Speaking…'
    : thinking
      ? 'Thinking…'
      : voice.active
        ? 'Listening…'
        : micOn && !voice.supported
          ? 'Voice input is not supported in this browser — type below'
          : 'Microphone off'

  return (
    <div
      role="dialog"
      aria-label="Voice chat with Neuro"
      className="fixed inset-0 z-[80] flex flex-col bg-origin-border"
      style={{ backgroundImage: 'var(--surface-wrap)' }}
    >
      <div className="flex items-center gap-2.5 px-4 pt-4">
        <span className="cut-sm bg-gold font-heading text-on-gold px-2.5 py-[3px] text-[11px] font-semibold tracking-[0.22em]">
          NEURO
        </span>
        <span className="text-text-muted text-sm">Voice</span>
        <button
          type="button"
          onClick={close}
          aria-label="Close voice chat"
          className="text-text-muted hover:bg-secondary-hover hover:text-text ml-auto flex size-9 items-center justify-center rounded-md transition-colors duration-150"
        >
          <X className="size-5" aria-hidden="true" />
        </button>
      </div>

      <div className="laptop:grid-cols-[1fr_380px] laptop:grid-rows-1 grid min-h-0 flex-1 grid-rows-[auto_1fr]">
        <div className="flex flex-col items-center justify-center gap-4 px-6 py-4">
          <div
            className="transition-[filter] duration-300"
            style={{
              filter: speaking
                ? 'drop-shadow(0 0 26px var(--gold))'
                : thinking
                  ? 'drop-shadow(0 0 10px var(--gold-700))'
                  : 'drop-shadow(0 0 4px var(--gold-700))',
            }}
          >
            <AgentAvatar state={avatarState} size={250} />
          </div>
          <p aria-live="polite" className="text-text-muted min-h-6 text-center text-sm">
            {status}
          </p>
          <p className="text-text min-h-14 max-w-xl text-center text-lg leading-snug">
            {voice.interim}
          </p>
          <div className="flex flex-wrap items-center justify-center gap-2">
            <Button
              type="button"
              variant={micOn ? 'primary' : 'secondary'}
              size="sm"
              onClick={() => setMicOn((value) => !value)}
            >
              {micOn ? (
                <Mic aria-hidden="true" className="size-4" />
              ) : (
                <MicOff aria-hidden="true" className="size-4" />
              )}
              {micOn ? 'Listening' : 'Microphone off'}
            </Button>
            <Button
              type="button"
              variant={lang === 'bs-BA' ? 'selected' : 'ghost'}
              size="sm"
              onClick={() => setLang('bs-BA')}
            >
              Bosanski
            </Button>
            <Button
              type="button"
              variant={lang === 'en-GB' ? 'selected' : 'ghost'}
              size="sm"
              onClick={() => setLang('en-GB')}
            >
              English
            </Button>
            {speaking && (
              <Button type="button" variant="secondary" size="sm" onClick={() => stopSpeaking()}>
                <Square aria-hidden="true" className="size-3.5" /> Stop voice
              </Button>
            )}
          </div>
          <p className="text-text-muted max-w-md text-center text-xs">
            Just speak — when you pause for a moment or say “send message”, it goes to Neuro. His
            replies stay short and are spoken in English.
          </p>
        </div>

        <div className="laptop:border-l border-table-line flex min-h-0 flex-col px-4 pb-4">
          <div ref={scrollRef} className="min-h-24 flex-1 space-y-3 overflow-y-auto py-2">
            {messages.length === 0 ? (
              <p className="text-text-muted text-sm">
                Nothing yet. Speak, or type below — the conversation is saved like any other chat
                with Neuro.
              </p>
            ) : (
              messages.map((message, index) => (
                <div key={index} className="flex flex-col gap-1">
                  <span className="text-text-muted text-[11px] font-semibold tracking-wide uppercase">
                    {message.role === 'user' ? 'You' : 'Neuro'}
                  </span>
                  <p className="text-sm whitespace-pre-line">{message.text}</p>
                </div>
              ))
            )}
            {thinking && <CoreLoader variant="inline" size={36} label="Neuro is thinking" />}
          </div>
          <form
            className="flex gap-2 pt-2"
            onSubmit={(event) => {
              event.preventDefault()
              send(typed)
              setTyped('')
            }}
          >
            <Input
              aria-label="Type a message"
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
              placeholder="Type instead of speaking…"
            />
            <Button
              type="submit"
              variant="secondary"
              size="sm"
              disabled={!typed.trim() || thinking}
            >
              <Send aria-hidden="true" className="size-4" /> Send
            </Button>
          </form>
        </div>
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
