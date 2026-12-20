import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { GoalsPage } from './GoalsPage'

interface Call {
  method: string
  url: string
  body: unknown
}

const calls: Call[] = []

const GOAL = {
  id: 'g1',
  title: 'Buy a laptop',
  text: 'For work.',
  domain: 'finances',
  target_date: '2027-08-31',
  target_amount_bam: '1800.00',
  monthly_saving_bam: null,
  saved_this_month_bam: '0.00',
  finance_note: '',
  status: 'active',
  created_at: '2026-12-18T00:00:00Z',
  updated_at: '2026-12-18T00:00:00Z',
}

function stubFetch(goals: unknown[]) {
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
      if (method === 'POST' && url === '/api/goals') return json(GOAL, 201)
      if (method === 'PATCH') return json({ ...GOAL, status: 'completed' })
      if (url === '/api/domains') {
        return json([
          { key: 'body', label: 'Body' },
          { key: 'finances', label: 'Finances' },
        ])
      }
      if (url === '/api/goals') return json(goals)
      return json([])
    }),
  )
}

function renderPage(goals: unknown[] = []) {
  stubFetch(goals)
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <GoalsPage />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  calls.length = 0
  vi.unstubAllGlobals()
})

describe('GoalsPage', () => {
  it('has no add/edit controls and only extends from the card', async () => {
    const user = userEvent.setup()
    renderPage([GOAL])

    expect(await screen.findByText('Buy a laptop')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Add goal/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Edit Buy a laptop' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Extend' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Extend goal' }))
    fireEvent.change(dialog.getByLabelText('New target date'), {
      target: { value: '2028-01-31' },
    })
    await user.click(dialog.getByRole('button', { name: 'Extend goal' }))

    await waitFor(() => {
      const patch = calls.find((call) => call.method === 'PATCH')
      expect(patch?.url).toContain('/api/goals/g1/status')
      expect(patch?.body).toEqual({ status: 'extended', target_date: '2028-01-31' })
    })
  })

  it('renders a goal without deadline or domain', async () => {
    renderPage([{ ...GOAL, title: 'Be better dressed', domain: null, target_date: null }])

    expect(await screen.findByText('Be better dressed')).toBeInTheDocument()
    expect(screen.getByText(/No deadline/)).toBeInTheDocument()
  })

  it('marks an open goal completed from its card', async () => {
    const user = userEvent.setup()
    renderPage([GOAL])

    await user.click(await screen.findByRole('button', { name: 'Mark completed' }))

    await waitFor(() => {
      const patch = calls.find((call) => call.method === 'PATCH')
      expect(patch?.url).toContain('/api/goals/g1/status')
      expect(patch?.body).toEqual({ status: 'completed' })
    })
  })
})
