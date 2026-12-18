import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { useUiStore } from '@/stores/ui-store'
import { DomainFinanceForm } from './DomainFinanceForm'

const calls: { method: string; url: string; body: unknown }[] = []

function stubFetch(connected: boolean) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      const body = init?.body ? JSON.parse(String(init.body)) : null
      calls.push({ method, url, body })
      const json = (data: unknown, status = 200) =>
        ({
          ok: status >= 200 && status < 300,
          status,
          json: async () => data,
        }) as unknown as Response
      if (method === 'POST' && url === '/api/finances/domain-entries') {
        return json(
          {
            id: 't1',
            ...(body as Record<string, unknown>),
            kind: 'planned',
            status: 'completed',
            at: '2026-12-18T12:00',
            category_id: null,
            category: 'Other',
            monthly_id: null,
            period_month: null,
            domain: 'body',
            closes_month: null,
            repeats: false,
            source: 'manual',
            clarification: {
              agent_slug: 'ledger',
              question: 'Should this repeat monthly or was it one-time?',
              title: 'Gym membership',
            },
          },
          201,
        )
      }
      if (url === '/api/finances/links') {
        return json([
          { domain: 'body', connected },
          { domain: 'goals', connected: false },
          { domain: 'car', connected: false },
          { domain: 'schedule', connected: false },
        ])
      }
      return json([])
    }),
  )
}

function renderForm(connected: boolean) {
  stubFetch(connected)
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <DomainFinanceForm domain="body" />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  calls.length = 0
  vi.unstubAllGlobals()
  useUiStore.setState({ chatOpen: false, chatAgent: 'neuro', chatClarify: null })
})

describe('DomainFinanceForm', () => {
  it('renders nothing while the domain is not connected', async () => {
    const { container } = renderForm(false)
    await waitFor(() => expect(calls.some((c) => c.url.includes('/links'))).toBe(true))
    expect(container).toBeEmptyDOMElement()
  })

  it('posts a domain entry with its tag', async () => {
    const user = userEvent.setup()
    renderForm(true)

    await user.type(await screen.findByLabelText('Title'), 'Gym membership')
    await user.type(screen.getByLabelText(/Amount/), '50')
    await user.click(screen.getByRole('button', { name: 'Add to Finances' }))

    await waitFor(() => {
      const post = calls.find((c) => c.method === 'POST')
      expect(post?.body).toMatchObject({
        domain: 'body',
        type: 'expense',
        title: 'Gym membership',
        amount: 50,
        kind: 'planned',
      })
    })
    // The entry's clarification opens chat with Ledger active.
    await waitFor(() => {
      const state = useUiStore.getState()
      expect(state.chatOpen).toBe(true)
      expect(state.chatAgent).toBe('ledger')
      expect(state.chatClarify?.question).toContain('monthly')
    })
  })
})
