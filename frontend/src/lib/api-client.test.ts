import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiPostStream } from './api-client'

afterEach(() => {
  vi.unstubAllGlobals()
})

function streamResponse(chunks: string[]): Response {
  const encoder = new TextEncoder()
  const stream = new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
  return new Response(stream, { status: 200 })
}

describe('apiPostStream', () => {
  it('emits events split across chunk boundaries, including the tail', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        streamResponse(['{"type":"routed","agent":"sum', 'mit"}\n{"type":"fin', 'al"}']),
      ),
    )
    const events: unknown[] = []

    await apiPostStream('/api/chat?stream=true', { message: 'hi' }, (event) => {
      events.push(event)
    })

    expect(events).toEqual([{ type: 'routed', agent: 'summit' }, { type: 'final' }])
  })

  it('surfaces a backend error detail before streaming starts', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          new Response(JSON.stringify({ detail: 'provider down' }), {
            status: 502,
            headers: { 'Content-Type': 'application/json' },
          }),
      ),
    )

    await expect(
      apiPostStream('/api/chat?stream=true', { message: 'hi' }, () => {}),
    ).rejects.toThrow('provider down')
  })
})
