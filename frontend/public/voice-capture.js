/* global AudioWorkletProcessor, registerProcessor */

// Runs on the browser's audio thread: hands the microphone's samples to the
// page in small blocks (mono, the device's own sample rate). Plain JavaScript
// in public/, because an audio worklet is loaded by URL, not bundled.
const BLOCK_SIZE = 2048
// Firefox passes no samples at all while the input is completely silent (a
// muted microphone); the silence still has to be counted.
const SILENCE = new Float32Array(128)

class VoiceCapture extends AudioWorkletProcessor {
  constructor() {
    super()
    this.block = new Float32Array(BLOCK_SIZE)
    this.filled = 0
  }

  process(inputs) {
    const samples = inputs[0]?.[0] ?? SILENCE
    for (const sample of samples) {
      this.block[this.filled] = sample
      this.filled += 1
      if (this.filled === BLOCK_SIZE) {
        this.port.postMessage(this.block, [this.block.buffer])
        this.block = new Float32Array(BLOCK_SIZE)
        this.filled = 0
      }
    }
    return true
  }
}

registerProcessor('voice-capture', VoiceCapture)
