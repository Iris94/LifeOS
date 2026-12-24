/** Whisper works on 16 kHz mono; sending more only makes the upload bigger. */
const WAV_RATE = 16_000

/** Sound shorter than this in a row is a click, not the start of speech. */
const START_MS = 120
/** Kept from before speech was noticed, so the first word is whole. */
const PRE_ROLL_MS = 600
/** A pause this long ends the utterance. */
export const SILENCE_MS = 1800
/** How much of that pause stays in the recording. */
const TAIL_MS = 300
/** Less voice than this in the whole utterance is noise and is dropped. */
const MIN_VOICE_MS = 300
export const MAX_UTTERANCE_MS = 120_000

/** The quietest moment of this window is the room's background level. */
const FLOOR_WINDOW_MS = 3000
const MIN_THRESHOLD = 0.008
const MAX_THRESHOLD = 0.05

export type RecorderEvent = 'start' | 'drop' | { samples: Float32Array }

function loudness(samples: Float32Array): number {
  let sum = 0
  for (const sample of samples) sum += sample * sample
  return Math.sqrt(sum / samples.length)
}

/**
 * Cuts a continuous stream of microphone blocks into utterances. Speech is
 * sound clearly above the room's own level, which is measured all the time,
 * so a fan or a noisy microphone does not count as speech for long.
 */
export class UtteranceRecorder {
  private readonly rate: number
  private blocks: Float32Array[] = []
  private levels: { level: number; ms: number }[] = []
  private speaking = false
  private loudMs = 0
  private quietMs = 0
  private voiceMs = 0

  constructor(rate: number) {
    this.rate = rate
  }

  /** Feeds one block; returns what it changed, if anything. */
  push(samples: Float32Array): RecorderEvent | null {
    const ms = this.toMs(samples.length)
    const level = loudness(samples)
    const threshold = this.threshold(level, ms)
    this.blocks.push(samples)

    if (!this.speaking) {
      this.loudMs = level >= threshold ? this.loudMs + ms : 0
      while (this.recordedMs() - this.toMs(this.blocks[0].length) >= PRE_ROLL_MS) {
        this.blocks.shift()
      }
      if (this.loudMs < START_MS) return null
      this.speaking = true
      this.voiceMs = this.loudMs
      return 'start'
    }

    // Speech fades out, so it ends at a lower level than it starts.
    if (level >= threshold * 0.7) {
      this.voiceMs += ms
      this.quietMs = 0
    } else {
      this.quietMs += ms
    }
    const over = this.quietMs >= SILENCE_MS || this.recordedMs() >= MAX_UTTERANCE_MS
    return over ? this.finish() : null
  }

  /** Ends the utterance now; null when nobody is speaking. */
  finish(): RecorderEvent | null {
    if (!this.speaking) return null
    const enough = this.voiceMs >= MIN_VOICE_MS
    const cut = Math.max(0, Math.round(((this.quietMs - TAIL_MS) / 1000) * this.rate))
    const total = this.blocks.reduce((sum, block) => sum + block.length, 0)
    const samples = new Float32Array(total)
    let offset = 0
    for (const block of this.blocks) {
      samples.set(block, offset)
      offset += block.length
    }
    this.reset()
    return enough ? { samples: samples.subarray(0, total - cut) } : 'drop'
  }

  /** Forgets the recording; the measured room level stays. */
  reset() {
    this.blocks = []
    this.speaking = false
    this.loudMs = 0
    this.quietMs = 0
    this.voiceMs = 0
  }

  private toMs(length: number): number {
    return (length / this.rate) * 1000
  }

  private recordedMs(): number {
    return this.toMs(this.blocks.reduce((sum, block) => sum + block.length, 0))
  }

  private threshold(level: number, ms: number): number {
    this.levels.push({ level, ms })
    let windowMs = this.levels.reduce((sum, entry) => sum + entry.ms, 0)
    while (windowMs > FLOOR_WINDOW_MS && this.levels.length > 1) {
      windowMs -= this.levels.shift()!.ms
    }
    const floor = Math.min(...this.levels.map((entry) => entry.level))
    return Math.min(MAX_THRESHOLD, Math.max(MIN_THRESHOLD, floor * 3))
  }
}

/** Mono 16-bit WAV at 16 kHz (or at the source rate when that is lower). */
export function encodeWav(samples: Float32Array, sourceRate: number): Blob {
  const rate = Math.min(WAV_RATE, sourceRate)
  const step = sourceRate / rate
  const length = Math.floor(samples.length / step)
  const view = new DataView(new ArrayBuffer(44 + length * 2))
  const text = (offset: number, value: string) => {
    for (let i = 0; i < value.length; i += 1) view.setUint8(offset + i, value.charCodeAt(i))
  }
  text(0, 'RIFF')
  view.setUint32(4, 36 + length * 2, true)
  text(8, 'WAVEfmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, rate, true)
  view.setUint32(28, rate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  text(36, 'data')
  view.setUint32(40, length * 2, true)
  for (let i = 0; i < length; i += 1) {
    // The average of the samples that fall into one output sample.
    const from = Math.floor(i * step)
    const to = Math.max(from + 1, Math.floor((i + 1) * step))
    let sum = 0
    for (let j = from; j < to; j += 1) sum += samples[j]
    const value = Math.max(-1, Math.min(1, sum / (to - from)))
    view.setInt16(44 + i * 2, Math.round(value * 32767), true)
  }
  return new Blob([view.buffer as ArrayBuffer], { type: 'audio/wav' })
}
