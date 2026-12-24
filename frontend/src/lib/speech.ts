import { useUiStore } from '@/stores/ui-store'
import { apiPostAudio } from './api-client'
import { stripEmoji } from './format'

const MAX_SPOKEN_CHARS = 900

/**
 * Make chat text speakable: code becomes a spoken pause note, links
 * keep their label, markdown and bare URLs go away, and anything past
 * the cap is cut at a sentence boundary (the full text stays in the
 * transcript; only the voice is abbreviated).
 */
export function cleanSpeakable(text: string): string {
  let out = text
  out = out.replace(/```[\s\S]*?```/g, ' Code omitted. ')
  out = out.replace(/`([^`]+)`/g, '$1')
  out = out.replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
  out = out.replace(/https?:\/\/\S+/g, '')
  out = stripEmoji(out)
  out = out
    .replace(/[#>*_`~|]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  if (out.length > MAX_SPOKEN_CHARS) {
    const cut = out.slice(0, MAX_SPOKEN_CHARS)
    const boundary = Math.max(cut.lastIndexOf('. '), cut.lastIndexOf('! '), cut.lastIndexOf('? '))
    out = (boundary > 200 ? cut.slice(0, boundary + 1) : cut).trim()
  }
  return out
}

let generation = 0
let currentAudio: HTMLAudioElement | null = null
let currentUrl: string | null = null

function setSpeaking(value: boolean) {
  useUiStore.setState({ speaking: value })
}

function browserSpeak(text: string, gen: number, onDone?: () => void): boolean {
  if (!('speechSynthesis' in window)) return false
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = 'en-GB'
  const voices = window.speechSynthesis.getVoices()
  const preferred =
    voices.find(
      (v) =>
        v.lang.toLowerCase().startsWith('en-gb') && /ryan|daniel|george|arthur|brian/i.test(v.name),
    ) ??
    voices.find((v) => v.lang.toLowerCase().startsWith('en-gb')) ??
    voices.find((v) => v.lang.toLowerCase().startsWith('en'))
  if (preferred) utterance.voice = preferred
  utterance.rate = 1
  utterance.pitch = 0.95
  utterance.onend = () => {
    if (gen === generation) {
      setSpeaking(false)
      onDone?.()
    }
  }
  utterance.onerror = () => {
    if (gen === generation) {
      setSpeaking(false)
      onDone?.()
    }
  }
  window.speechSynthesis.speak(utterance)
  return true
}

export function stopSpeaking() {
  generation += 1
  if (currentAudio) {
    currentAudio.pause()
    currentAudio = null
  }
  if (currentUrl) {
    URL.revokeObjectURL(currentUrl)
    currentUrl = null
  }
  if ('speechSynthesis' in window) window.speechSynthesis.cancel()
  useUiStore.setState({ speaking: false, blockedSpeech: null })
}

/**
 * Speak ``text`` with the server's British voice (Ryan); if that is
 * unreachable, fall back to the browser's British voice. A browser that
 * refuses sound before the first click gets no fallback: the text waits in
 * ``blockedSpeech`` for the Play button. ``onDone`` fires when playback
 * ends (or immediately for empty or blocked text).
 */
export async function speak(text: string, onDone?: () => void): Promise<void> {
  const clean = cleanSpeakable(text)
  if (!clean) {
    onDone?.()
    return
  }
  stopSpeaking()
  const gen = generation
  setSpeaking(true)
  try {
    const blob = await apiPostAudio('/api/voice/speak', { text: clean })
    if (gen !== generation) return
    const url = URL.createObjectURL(blob)
    currentUrl = url
    const audio = new Audio(url)
    currentAudio = audio
    audio.onended = () => {
      if (gen === generation) {
        setSpeaking(false)
        onDone?.()
      }
    }
    audio.onerror = () => {
      if (gen !== generation) return
      if (!browserSpeak(clean, gen, onDone)) {
        setSpeaking(false)
        onDone?.()
      }
    }
    await audio.play()
  } catch (error) {
    if (gen !== generation) return
    if (error instanceof DOMException && error.name === 'NotAllowedError') {
      stopSpeaking()
      useUiStore.setState({ blockedSpeech: clean })
      onDone?.()
      return
    }
    if (!browserSpeak(clean, gen, onDone)) {
      setSpeaking(false)
      onDone?.()
    }
  }
}
