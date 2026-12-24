import { useCallback, useEffect, useRef, useState } from 'react'
import { z } from 'zod'

import { apiPostWav } from '@/lib/api-client'
import { encodeWav, UtteranceRecorder, type RecorderEvent } from '@/lib/voice-audio'

const transcriptSchema = z.object({ text: z.string() })

export type VoiceInputPhase = 'off' | 'starting' | 'listening' | 'hearing' | 'transcribing'

/** Why the microphone could not be opened, in words the user can act on. */
function microphoneError(error: unknown): string {
  const name = error instanceof Error ? error.name : ''
  if (name === 'NotAllowedError') {
    return 'The microphone is blocked. Allow it for this page in the browser, then turn it on again.'
  }
  if (name === 'NotFoundError') return 'No microphone was found.'
  if (name === 'NotReadableError') return 'The microphone is in use by another program.'
  return 'The microphone could not be started.'
}

/**
 * Hands-free voice input that works the same in every browser: the page only
 * records, notices when you stop speaking, and the server turns the recording
 * into text. The microphone stays open while `enabled`, but nothing is
 * recorded while `paused` (Neuro thinks or speaks), so he never hears himself.
 */
export function useVoiceInput({
  enabled,
  paused,
  onText,
  onFail,
}: {
  enabled: boolean
  paused: boolean
  onText: (text: string) => void
  /** Voice input cannot go on; the reason is in `error`. */
  onFail: () => void
}) {
  const [phase, setPhase] = useState<VoiceInputPhase>('off')
  const [error, setError] = useState<string | null>(null)
  const latest = useRef({ paused, onText, onFail })
  latest.current = { paused, onText, onFail }
  const finishRef = useRef<(() => void) | null>(null)

  useEffect(() => {
    if (!enabled) return
    let stopped = false
    let busy = false
    let stream: MediaStream | null = null
    let context: AudioContext | null = null
    const upload = new AbortController()
    setError(null)
    setPhase('starting')

    const fail = (message: string) => {
      if (stopped) return
      setError(message)
      latest.current.onFail()
    }

    const handle = async (event: RecorderEvent | null, rate: number) => {
      if (event === null) return
      if (event === 'start') return setPhase('hearing')
      if (event === 'drop') return setPhase('listening')
      busy = true
      setPhase('transcribing')
      try {
        const wav = encodeWav(event.samples, rate)
        const { text } = await apiPostWav(
          '/api/voice/transcribe',
          wav,
          transcriptSchema,
          upload.signal,
        )
        if (stopped) return
        if (text.trim()) latest.current.onText(text.trim())
        setPhase('listening')
      } catch (cause) {
        fail(cause instanceof Error ? cause.message : 'The recording could not be read.')
      } finally {
        busy = false
      }
    }

    const open = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        return fail('The microphone works only over HTTPS or on localhost.')
      }
      try {
        const opened = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        })
        stream = opened
        if (stopped) return opened.getTracks().forEach((track) => track.stop())
        const audio = new AudioContext()
        context = audio
        await audio.audioWorklet.addModule(`${import.meta.env.BASE_URL}voice-capture.js`)
        if (stopped) return
        const recorder = new UtteranceRecorder(audio.sampleRate)
        const capture = new AudioWorkletNode(audio, 'voice-capture')
        let heard = false
        capture.port.onmessage = ({ data }: MessageEvent<Float32Array>) => {
          if (stopped) return
          if (!heard) {
            heard = true
            setPhase('listening')
          }
          if (busy) return
          if (latest.current.paused) {
            recorder.reset()
            setPhase('listening')
            return
          }
          void handle(recorder.push(data), audio.sampleRate)
        }
        finishRef.current = () => void handle(recorder.finish(), audio.sampleRate)
        opened.getAudioTracks()[0].onended = () => fail('The microphone was disconnected.')
        audio.createMediaStreamSource(opened).connect(capture)
        // The node's output is silent; connecting it keeps the graph running.
        capture.connect(audio.destination)
        void audio.resume()
      } catch (cause) {
        fail(microphoneError(cause))
      }
    }
    void open()

    return () => {
      stopped = true
      finishRef.current = null
      upload.abort()
      stream?.getTracks().forEach((track) => track.stop())
      void context?.close()
      setPhase('off')
    }
  }, [enabled])

  /** Sends what was said so far without waiting for the pause. */
  const sendNow = useCallback(() => finishRef.current?.(), [])

  return { phase, error, sendNow }
}
