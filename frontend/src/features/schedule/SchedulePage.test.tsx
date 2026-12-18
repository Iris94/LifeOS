import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { SchedulePage } from './SchedulePage'

const now = new Date()
const pad = (n: number) => String(n).padStart(2, '0')
const EVENT_DATE = `${now.getFullYear() - 30}-${pad(now.getMonth() + 1)}-${pad(Math.min(now.getDate() + 2, 28))}`

const EVENT = {
  id: 'e1',
  title: "Mum's birthday",
  event_date: EVENT_DATE,
  kind: 'birthday',
  yearly: true,
  remind_before_days: 7,
  notes: '',
  domain: null,
  amount_bam: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

const NOTE = {
  id: 'n1',
  text: 'Call the dentist',
  on_date: null,
  done: false,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

const calls: { method: string; url: string }[] = []

function stubFetch() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      calls.push({ method, url })
      const json = (data: unknown) =>
        ({ ok: true, status: 200, json: async () => data }) as unknown as Response
      if (method === 'PATCH' && url.includes('/done')) return json({ ...NOTE, done: true })
      if (url === '/api/schedule/events') return json([EVENT])
      if (url === '/api/schedule/notes') return json([NOTE])
      return json([])
    }),
  )
}

afterEach(() => {
  calls.length = 0
  vi.unstubAllGlobals()
})

describe('SchedulePage', () => {
  it('shows the yearly event on its day and completes a note', async () => {
    stubFetch()
    const user = userEvent.setup()
    render(
      <QueryClientProvider client={new QueryClient()}>
        <SchedulePage />
      </QueryClientProvider>,
    )

    expect(await screen.findByText("Mum's birthday")).toBeInTheDocument()

    const dayCell = screen.getByRole('button', { name: /events$/ })
    await user.click(dayCell)
    expect(await screen.findByText(/every year/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Mark note done' }))
    await waitFor(() =>
      expect(
        calls.some((call) => call.method === 'PATCH' && call.url.includes('/notes/n1/done')),
      ).toBe(true),
    )
  })
})
