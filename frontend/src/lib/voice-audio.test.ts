import { describe, expect, it } from 'vitest'

import { encodeWav, UtteranceRecorder, type RecorderEvent } from './voice-audio'

const RATE = 48_000
const BLOCK = 2048

/** Feeds `ms` of a steady tone (0 is silence) and returns what happened. */
function feed(recorder: UtteranceRecorder, ms: number, level: number): RecorderEvent[] {
  const events: RecorderEvent[] = []
  for (let sent = 0; sent < (ms / 1000) * RATE; sent += BLOCK) {
    const event = recorder.push(
      Float32Array.from({ length: BLOCK }, (_, i) => (i % 2 ? level : -level)),
    )
    if (event) events.push(event)
  }
  return events
}

describe('UtteranceRecorder', () => {
  it('cuts one utterance out of the silence around it', () => {
    const recorder = new UtteranceRecorder(RATE)
    expect(feed(recorder, 5000, 0.001)).toEqual([])
    expect(feed(recorder, 1000, 0.1)).toEqual(['start'])
    const [event] = feed(recorder, 2500, 0.001)
    const seconds = (event as { samples: Float32Array }).samples.length / RATE
    // One second of speech, the pre-roll and a short tail; not the pauses.
    expect(seconds).toBeGreaterThan(1.2)
    expect(seconds).toBeLessThan(2.1)
  })

  it('keeps a short pause inside the sentence', () => {
    const recorder = new UtteranceRecorder(RATE)
    feed(recorder, 1000, 0.001)
    feed(recorder, 800, 0.1)
    expect(feed(recorder, 1000, 0.001)).toEqual([])
    expect(feed(recorder, 800, 0.1)).toEqual([])
    expect(feed(recorder, 2500, 0.001)).toHaveLength(1)
  })

  it('ignores a click and drops a sound too short to be a word', () => {
    const recorder = new UtteranceRecorder(RATE)
    feed(recorder, 1000, 0.001)
    expect(feed(recorder, 60, 0.3)).toEqual([])
    feed(recorder, 1000, 0.001)
    expect(feed(recorder, 170, 0.3)).toEqual(['start'])
    expect(feed(recorder, 2500, 0.001)).toEqual(['drop'])
  })

  it('learns the level of a steady noise', () => {
    const recorder = new UtteranceRecorder(RATE)
    feed(recorder, 1000, 0.001)
    feed(recorder, 8000, 0.012) // A fan starts; it may cost one recording.
    expect(feed(recorder, 20_000, 0.012)).toEqual([])
    expect(feed(recorder, 500, 0.1)).toEqual(['start'])
  })

  it('sends at once when asked to, and has nothing to send in silence', () => {
    const recorder = new UtteranceRecorder(RATE)
    feed(recorder, 1000, 0.001)
    expect(recorder.finish()).toBeNull()
    feed(recorder, 1000, 0.1)
    expect(recorder.finish()).toHaveProperty('samples')
    expect(recorder.finish()).toBeNull()
  })
})

describe('encodeWav', () => {
  it('writes 16 kHz mono PCM', async () => {
    const wav = encodeWav(new Float32Array(RATE).fill(0.5), RATE)
    const buffer = await wav.arrayBuffer()
    const view = new DataView(buffer)
    expect(wav.type).toBe('audio/wav')
    expect(new TextDecoder().decode(buffer.slice(0, 4))).toBe('RIFF')
    expect(view.getUint32(24, true)).toBe(16_000)
    expect(view.getUint32(40, true)).toBe(32_000)
    expect(view.byteLength).toBe(32_044)
    expect(view.getInt16(44, true)).toBe(Math.round(0.5 * 32767))
  })
})
