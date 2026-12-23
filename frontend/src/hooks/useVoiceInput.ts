import { useCallback, useEffect, useRef, useState } from 'react'

/** Minimal shape of the Web Speech recognition API (not in TS DOM lib). */
interface RecognitionAlternative {
  transcript: string
}
interface RecognitionResultLike {
  isFinal: boolean
  [index: number]: RecognitionAlternative
}
interface RecognitionEventLike {
  resultIndex: number
  results: { length: number; [index: number]: RecognitionResultLike }
}
interface RecognitionLike {
  continuous: boolean
  interimResults: boolean
  lang: string
  onresult: ((event: RecognitionEventLike) => void) | null
  onerror: ((event: { error?: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}
type RecognitionCtor = new () => RecognitionLike

function recognitionCtor(): RecognitionCtor | null {
  const w = window as unknown as {
    SpeechRecognition?: RecognitionCtor
    webkitSpeechRecognition?: RecognitionCtor
  }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

const SEND_KEYWORDS = /(send message|send it|pošalji poruku|pošalji|posalji)\s*[.!?]*$/i
const SILENCE_MS = 1600

/**
 * Hands-free dictation over the browser's SpeechRecognition: interim
 * text streams in, and a finished utterance is sent after a short
 * silence or when the user says a send keyword. Recognition restarts
 * itself while active; it pauses while ``paused`` (agent speaking or
 * thinking) so the mic never hears the reply coming out of speakers.
 */
export function useVoiceInput({
  lang,
  onSend,
  paused,
}: {
  lang: string
  onSend: (text: string) => void
  paused: boolean
}) {
  const supported = typeof window !== 'undefined' && recognitionCtor() !== null
  const [active, setActive] = useState(false)
  const [interim, setInterim] = useState('')
  const recognitionRef = useRef<RecognitionLike | null>(null)
  const activeRef = useRef(false)
  const pausedRef = useRef(paused)
  const finalRef = useRef('')
  const timerRef = useRef<number | null>(null)
  const restartRef = useRef<number | null>(null)
  const sendRef = useRef(onSend)
  sendRef.current = onSend
  pausedRef.current = paused

  const clearTimers = useCallback(() => {
    if (timerRef.current !== null) window.clearTimeout(timerRef.current)
    if (restartRef.current !== null) window.clearTimeout(restartRef.current)
    timerRef.current = null
    restartRef.current = null
  }, [])

  const flush = useCallback(() => {
    const text = finalRef.current.trim()
    finalRef.current = ''
    setInterim('')
    if (text) sendRef.current(text)
  }, [])

  const startInternal = useCallback(() => {
    const Ctor = recognitionCtor()
    if (!Ctor || !activeRef.current || pausedRef.current) return
    const rec = new Ctor()
    recognitionRef.current = rec
    rec.continuous = true
    rec.interimResults = true
    rec.lang = lang
    rec.onresult = (event) => {
      let live = ''
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i]
        const piece = result[0]?.transcript ?? ''
        if (result.isFinal) {
          finalRef.current = `${finalRef.current} ${piece}`.trim()
        } else {
          live += piece
        }
      }
      setInterim(live)
      const combined = `${finalRef.current} ${live}`.trim()
      if (timerRef.current !== null) window.clearTimeout(timerRef.current)
      if (SEND_KEYWORDS.test(combined)) {
        finalRef.current = combined.replace(SEND_KEYWORDS, '').trim()
        flush()
        return
      }
      if (combined) {
        timerRef.current = window.setTimeout(flush, SILENCE_MS)
      }
    }
    rec.onerror = (event) => {
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        activeRef.current = false
        setActive(false)
      }
    }
    rec.onend = () => {
      if (recognitionRef.current === rec) recognitionRef.current = null
      if (activeRef.current && !pausedRef.current) {
        restartRef.current = window.setTimeout(startInternal, 250)
      }
    }
    try {
      rec.start()
    } catch {
      // Already started; the onend restart covers the lifecycle.
    }
  }, [flush, lang])

  const start = useCallback(() => {
    if (!supported) return
    activeRef.current = true
    setActive(true)
    startInternal()
  }, [startInternal, supported])

  const stop = useCallback(() => {
    activeRef.current = false
    setActive(false)
    clearTimers()
    recognitionRef.current?.abort()
    recognitionRef.current = null
    finalRef.current = ''
    setInterim('')
  }, [clearTimers])

  // Pause while the agent speaks/thinks; resume afterwards if still on.
  useEffect(() => {
    if (paused) {
      recognitionRef.current?.abort()
      recognitionRef.current = null
    } else if (activeRef.current) {
      startInternal()
    }
  }, [paused, startInternal])

  // Language switch restarts recognition in the new language.
  useEffect(() => {
    if (activeRef.current && !pausedRef.current) {
      recognitionRef.current?.abort()
      recognitionRef.current = null
      startInternal()
    }
    // startInternal already depends on lang; this effect only reacts to it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lang])

  useEffect(() => stop, [stop])

  return { supported, active, interim, start, stop }
}
