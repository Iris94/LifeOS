import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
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

const calls: { method: string; url: string; body: unknown }[] = []

function stubFetch() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      const body = init?.body ? JSON.parse(String(init.body)) : null
      calls.push({ method, url, body })
      const json = (data: unknown) =>
        ({ ok: true, status: 200, json: async () => data }) as unknown as Response
      if (method === 'PATCH' && url.includes('/done')) return json({ ...NOTE, done: true })
      if (method === 'POST' && url === '/api/schedule/events')
        return json({ ...EVENT, ...(body as Record<string, unknown>) })
      if (method === 'PATCH' && url.startsWith('/api/schedule/events/'))
        return json({ ...EVENT, ...(body as Record<string, unknown>) })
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

    expect((await screen.findAllByText("Mum's birthday")).length).toBeGreaterThan(0)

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

  it('adds an event by hand from the modal', async () => {
    stubFetch()
    const user = userEvent.setup()
    render(
      <QueryClientProvider client={new QueryClient()}>
        <SchedulePage />
      </QueryClientProvider>,
    )

    await user.click(await screen.findByRole('button', { name: 'Add event' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Add event' }))
    await user.type(dialog.getByLabelText('Title'), 'Dentist')
    await user.click(dialog.getByRole('button', { name: 'Add event' }))

    await waitFor(() => {
      const post = calls.find((call) => call.method === 'POST')
      expect(post?.url).toBe('/api/schedule/events')
      expect(post?.body).toMatchObject({ title: 'Dentist' })
    })
  })

  it('edits an existing event from its card', async () => {
    stubFetch()
    const user = userEvent.setup()
    render(
      <QueryClientProvider client={new QueryClient()}>
        <SchedulePage />
      </QueryClientProvider>,
    )

    await user.click(await screen.findByRole('button', { name: /events$/ }))
    await user.click(await screen.findByRole('button', { name: "Edit Mum's birthday" }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Edit event' }))
    const titleInput = dialog.getByLabelText('Title')
    await user.clear(titleInput)
    await user.type(titleInput, "Mum's birthday (moved)")
    await user.click(dialog.getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      const patch = calls.find((call) => call.method === 'PATCH' && call.url.includes('/events/e1'))
      expect(patch?.body).toMatchObject({ title: "Mum's birthday (moved)" })
    })
  })
})
