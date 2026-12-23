import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { IntegrationsPanel } from './IntegrationsPanel'

afterEach(() => vi.unstubAllGlobals())

describe('IntegrationsPanel', () => {
  it('saves a secret, tests it and never keeps it on the page', async () => {
    const calls: { method: string; url: string; body: unknown }[] = []
    let connected = false
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: unknown, init?: RequestInit) => {
        const url = String(input)
        const method = init?.method ?? 'GET'
        if (method !== 'GET') {
          calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : null })
        }
        if (method === 'PUT') {
          connected = true
          return { ok: true, status: 204, json: async () => null } as unknown as Response
        }
        const data = url.endsWith('/test')
          ? { ok: true, detail: '3 personal repositories' }
          : [
              {
                kind: 'github',
                label: 'GitHub',
                secret_label: 'Token',
                help: 'Contents read and write.',
                connected,
                status: 'untested',
                last_error: '',
              },
            ]
        return { ok: true, status: 200, json: async () => data } as unknown as Response
      }),
    )
    render(
      <QueryClientProvider client={new QueryClient()}>
        <IntegrationsPanel />
      </QueryClientProvider>,
    )
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText('Token'), 'example-token')
    await user.click(screen.getByRole('button', { name: 'Connect' }))

    expect(await screen.findByText('3 personal repositories')).toBeInTheDocument()
    expect(calls.map(({ method, url }) => `${method} ${url}`)).toEqual([
      'PUT /api/integrations/github',
      'POST /api/integrations/github/test',
    ])
    expect(calls[0].body).toEqual({ secret: 'example-token' })
    await waitFor(() => expect(screen.getByLabelText(/^Token \(saved/)).toHaveValue(''))
  })
})
