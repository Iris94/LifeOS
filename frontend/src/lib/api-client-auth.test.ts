import { afterEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  getAccessToken: vi.fn(async () => 'test-token'),
  notifyUnauthorized: vi.fn(),
}))

vi.mock('./supabase', () => ({
  getAccessToken: mocks.getAccessToken,
  notifyUnauthorized: mocks.notifyUnauthorized,
}))

import { apiGet } from './api-client'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.clearAllMocks()
  mocks.getAccessToken.mockResolvedValue('test-token')
})

describe('api client auth', () => {
  it('attaches the Supabase access token as a Bearer header', async () => {
    const fetchMock = vi.fn(async (..._args: unknown[]) => Response.json({ ok: true }))
    vi.stubGlobal('fetch', fetchMock)

    await apiGet('/api/domains')

    const calls = fetchMock.mock.calls as unknown[][]
    const init = calls[0][1] as RequestInit
    const headers = init.headers as Record<string, string>
    expect(headers.Authorization).toBe('Bearer test-token')
  })

  it('notifies the auth gate on a 401 so the session is dropped', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Response.json({ detail: 'Missing access token' }, { status: 401 })),
    )

    await expect(apiGet('/api/domains')).rejects.toThrow('Missing access token')
    expect(mocks.notifyUnauthorized).toHaveBeenCalledTimes(1)
  })
})
