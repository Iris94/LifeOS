import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { DomainFinanceSummary } from './DomainFinanceSummary'

const calls: { method: string; url: string; body: unknown }[] = []

const ENTRY = {
  id: 't1',
  type: 'expense',
  kind: 'planned',
  status: 'completed',
  title: 'Gym membership',
  notes: '',
  amount: 50,
  at: '2026-12-18T12:00',
  category_id: null,
  category: 'Other',
  monthly_id: null,
  period_month: null,
  cadence: null,
  domain: 'body',
  closes_month: null,
  repeats: false,
  source: 'manual',
  clarification: null,
}

function stubFetch(entries: unknown[]) {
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
      if (method === 'GET' && url.startsWith('/api/finances/domain-entries')) {
        return json(entries)
      }
      if (method === 'PATCH' && url.startsWith('/api/finances/transactions/')) {
        return json({ ...ENTRY, ...((body as Record<string, unknown>) ?? {}) })
      }
      if (url === '/api/finances/categories') return json([])
      return json([])
    }),
  )
}

function renderSummary(entries: unknown[]) {
  stubFetch(entries)
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <DomainFinanceSummary domain="body" />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  calls.length = 0
  vi.unstubAllGlobals()
})

describe('DomainFinanceSummary', () => {
  it('renders nothing when no rows are tagged with the domain', async () => {
    const { container } = renderSummary([])
    await waitFor(() =>
      expect(
        calls.some((c) => c.method === 'GET' && c.url.includes('/domain-entries?domain=body')),
      ).toBe(true),
    )
    await waitFor(() => expect(container).toBeEmptyDOMElement())
  })

  it('shows tagged entries as Connected services cards and edits one', async () => {
    const user = userEvent.setup()
    renderSummary([ENTRY])

    expect(await screen.findByText('Gym membership')).toBeInTheDocument()
    expect(screen.getByText('Connected services')).toBeInTheDocument()
    expect(screen.getByText('50.00 KM')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Edit Gym membership' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Edit transaction' }))
    const titleInput = dialog.getByLabelText('Title')
    expect(titleInput).toHaveValue('Gym membership')
    await user.clear(titleInput)
    await user.type(titleInput, 'Gym dues')
    await user.click(dialog.getByRole('button', { name: 'Save changes' }))

    await waitFor(() => {
      const patch = calls.find((c) => c.method === 'PATCH')
      expect(patch?.url).toBe('/api/finances/transactions/t1')
      expect(patch?.body).toMatchObject({ title: 'Gym dues' })
    })
  })
})
