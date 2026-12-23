import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { FinancesPage } from './FinancesPage'
import type { FinanceOverview, Transaction } from './schemas'

function row(values: Partial<Transaction>): Transaction {
  return {
    id: 'bingo',
    type: 'expense',
    kind: null,
    status: 'completed',
    title: 'Bingo',
    notes: '',
    amount: 42.5,
    at: '2027-03-10T10:00',
    category_id: 'c1',
    category: 'Groceries',
    monthly_id: null,
    period_month: null,
    domain: null,
    extra_domains: [],
    project_id: null,
    closes_month: null,
    repeats: false,
    cadence: null,
    source: 'manual',
    clarification: null,
    ...values,
  }
}

const NETFLIX = row({
  id: 'netflix',
  title: 'Netflix',
  amount: 18,
  kind: 'subscription',
  status: 'expected',
  monthly_id: 'm1',
  period_month: '2027-03',
  repeats: true,
  cadence: 'monthly',
  source: 'system',
})
const EXTRA = row({
  id: 'extra',
  type: 'savings',
  title: 'Extra from February 2027',
  category: 'Extra money',
  category_id: null,
  closes_month: '2027-02',
  source: 'system',
})
const OVERVIEW: FinanceOverview = {
  month: '2027-03',
  facts: {
    received: 1000,
    expected_income: 0,
    spent: 42.5,
    reserved: 18,
    set_aside: 0,
    available: 939.5,
    in_hand: 957.5,
  },
  income: [{ category: 'Salary', amount: 1000 }],
  expenses: [
    { category: 'Groceries', amount: 42.5 },
    { category: 'Pets', amount: 10 },
    { category: 'Other', amount: 5 },
  ],
  savings_total: 140,
  savings_planned: [],
  monthly: [NETFLIX],
  yearly: [
    {
      id: 'y1',
      type: 'expense',
      kind: 'recurring',
      title: 'Car insurance',
      amount: 400,
      next_due: '2028-01-10',
    },
  ],
  domain_rows: [],
}

interface Call {
  url: string
  method: string
  body?: unknown
}

function stubFetch(): Call[] {
  const calls: Call[] = []
  const reply = (body: unknown) => ({ ok: true, status: 200, json: async () => body })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      if (method !== 'GET') {
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined })
        return reply(NETFLIX)
      }
      if (url.includes('/overview')) return reply(OVERVIEW)
      if (url.includes('/cash-flow')) {
        return reply([{ date: '2027-03-10', income: 1000, expense: 42.5 }])
      }
      if (url.includes('/categories')) {
        return reply([
          { id: 'c1', type: 'expense', name: 'Groceries' },
          { id: 'c2', type: 'expense', name: 'Fuel' },
          { id: 'c3', type: 'income', name: 'Salary' },
        ])
      }
      return reply({ items: [NETFLIX, row({}), EXTRA], total: 3 })
    }),
  )
  return calls
}

async function renderPage() {
  const calls = stubFetch()
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={queryClient}>
      <FinancesPage />
    </QueryClientProvider>,
  )
  // The first render also loads the chart chunk, which is slow on a cold run.
  await screen.findByText('Bingo', undefined, { timeout: 15_000 })
  return { calls, user: userEvent.setup() }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('FinancesPage', () => {
  it('shows the available money and what is still to pay', async () => {
    await renderPage()
    expect(screen.getAllByText('939.50 KM').length).toBeGreaterThan(0)
    expect(screen.getByText('1 of 1 still to pay, 18.00 KM')).toBeInTheDocument()
  })

  it('adds a transaction in local time and without a category', async () => {
    const { calls, user } = await renderPage()
    await user.click(screen.getByRole('button', { name: 'Manual entry' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Manual entry' }))
    expect(dialog.queryByLabelText('Category')).not.toBeInTheDocument()
    await user.type(dialog.getByLabelText('Title'), 'Konzum')
    await user.type(dialog.getByLabelText('Amount (KM)'), '12.30')
    await user.click(dialog.getByRole('button', { name: 'Add transaction' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(calls[0]).toMatchObject({
      url: '/api/finances/transactions',
      method: 'POST',
      body: { type: 'expense', title: 'Konzum', amount: 12.3 },
    })
    expect((calls[0].body as { at: string }).at).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/)
  })

  it('sends only the corrected category', async () => {
    const { calls, user } = await renderPage()
    await user.click(screen.getByRole('button', { name: 'Edit Bingo' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Edit transaction' }))
    await dialog.findByRole('option', { name: 'Fuel' })
    expect(dialog.queryByRole('option', { name: 'Salary' })).not.toBeInTheDocument()
    await user.selectOptions(dialog.getByLabelText('Category'), 'Fuel')
    await user.click(dialog.getByRole('button', { name: 'Save changes' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toEqual({
      url: '/api/finances/transactions/bingo',
      method: 'PATCH',
      body: { category_id: 'c2' },
    })
  })

  it('marks a monthly item as paid', async () => {
    const { calls, user } = await renderPage()
    await user.click(screen.getByRole('button', { name: /^Monthly/ }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Monthly' }))
    await user.click(dialog.getByRole('button', { name: 'Mark paid' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toEqual({
      url: '/api/finances/transactions/netflix/status',
      method: 'POST',
      body: { status: 'completed' },
    })
  })

  it('offers only actions that make sense for a row', async () => {
    await renderPage()
    expect(screen.getByRole('button', { name: 'Repeat Bingo' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Repeat Netflix' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Delete Extra/ })).not.toBeInTheDocument()
  })

  it('lists the entries of the main groups next to one chart', async () => {
    const { user } = await renderPage()
    await user.click(screen.getByRole('tab', { name: 'Expenses' }))
    const categories = within(screen.getByRole('region', { name: 'Categories' }))
    expect(categories.getByText('Pets')).toBeInTheDocument()
    expect(categories.getByText('not sorted yet')).toBeInTheDocument()
    expect(
      within(screen.getByRole('region', { name: 'Monthly' })).getByText('Netflix'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Yearly' })).not.toBeInTheDocument()
  })

  it('makes a payment repeat every year', async () => {
    const { calls, user } = await renderPage()
    await user.click(screen.getByRole('button', { name: 'Repeat Bingo' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Repeat Bingo' }))
    await user.click(dialog.getByRole('tab', { name: 'Every year' }))
    expect(dialog.getByText(/appears as expected in March 2028, then every year/)).toBeVisible()
    await user.click(dialog.getByRole('button', { name: 'Add to yearly' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toEqual({
      url: '/api/finances/transactions/bingo/repeat',
      method: 'POST',
      body: { kind: 'subscription', cadence: 'yearly' },
    })
  })

  it('lists yearly items with the month they come in', async () => {
    const { user } = await renderPage()
    await user.click(screen.getByRole('button', { name: /^Yearly/ }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Yearly' }))
    expect(dialog.getByText('Car insurance')).toBeInTheDocument()
    expect(dialog.getByText('January 2028')).toBeInTheDocument()
    expect(dialog.queryByText('Netflix')).not.toBeInTheDocument()
  })
})
