import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { FinancesPage } from './FinancesPage'

const TX = {
  id: '11111111-1111-4111-8111-111111111111',
  type: 'expense',
  amount_bam: 42.5,
  original_amount: null,
  original_currency: 'BAM',
  fx_estimated: false,
  balance_after_bam: null,
  merchant: 'BINGO MARKET',
  category_id: '22222222-2222-4222-8222-222222222222',
  category_name: 'Groceries',
  category_group: 'essential',
  subscription_id: null,
  subscription_cycle_id: null,
  source: 'manual',
  occurred_at: '2026-12-16T10:00:00Z',
  created_at: '2026-12-16T10:00:00Z',
  updated_at: '2026-12-16T10:00:00Z',
}

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as unknown as Response
}

function stubFetch() {
  const calls: { url: string; method: string; body?: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined })
      if (url.includes('/api/finances/transactions') && method === 'POST') return jsonResponse(TX)
      if (url.includes('/api/finances/transactions')) return jsonResponse({ items: [TX], total: 1 })
      if (url.includes('/api/finances/summary')) {
        return jsonResponse({
          as_of: '2026-12-16',
          current_balance_bam: null,
          balance_as_of: null,
          month_income_bam: 0,
          month_expenses_bam: 42.5,
          month_atm_bam: 0,
          breakdown_by_group: { essential: 42.5 },
          upcoming_subscriptions: [],
          missed_cycles: 0,
          paid_this_month: 0,
        })
      }
      if (url.includes('/api/finances/stats') && url.includes('group_by=day')) {
        return jsonResponse({
          group_by: 'day',
          points: [{ date: '2026-12-16', expenses: 42.5, income: 0, atm: 0 }],
        })
      }
      if (url.includes('/api/finances/stats')) {
        return jsonResponse({ group_by: 'group', points: [{ label: 'essential', value: 42.5 }] })
      }
      if (url.includes('/api/finances/categories')) return jsonResponse([])
      if (url.includes('/api/finances/subscriptions')) return jsonResponse([])
      return jsonResponse({ detail: 'not mocked' })
    }),
  )
  return calls
}

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <FinancesPage />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('FinancesPage', () => {
  it('lists transactions and opens the manual expense form from its card', async () => {
    const user = userEvent.setup()
    stubFetch()
    renderPage()

    expect(await screen.findByText('BINGO MARKET')).toBeInTheDocument()
    expect(screen.getByText('Groceries')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Manual transaction' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Manual transaction' }))
    await user.type(dialog.getByLabelText('Merchant'), 'Konzum')
    await user.type(dialog.getByLabelText('Amount (BAM)'), '12.30')
    await user.click(dialog.getByRole('button', { name: 'Add' }))

    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: 'Manual transaction' })).not.toBeInTheDocument(),
    )
  })
})
