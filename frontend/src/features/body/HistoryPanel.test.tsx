import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { HistoryPanel } from './HistoryPanel'

function makeLog(index: number, overrides: Record<string, unknown> = {}) {
  return {
    id: `11111111-1111-4111-8111-11111111111${index}`,
    template_id: null,
    workout_name: `Workout ${index}`,
    environment: 'home',
    color_key: null,
    icon_key: null,
    is_timed: false,
    performed_on: '2026-12-16',
    duration_sec: 900,
    exercises: [
      {
        exercise_id: 'Pushups',
        name: 'Pushups',
        mode: 'reps',
        sets: [{ reps: 42, duration_sec: null, weight_kg: null }],
      },
      {
        exercise_id: 'Squats',
        name: 'Squats',
        mode: 'reps',
        sets: [{ reps: 10, duration_sec: null, weight_kg: null }],
      },
      {
        exercise_id: 'Plank',
        name: 'Plank',
        mode: 'time',
        sets: [{ reps: null, duration_sec: 60, weight_kg: null }],
      },
    ],
    notes: null,
    created_by: 'user',
    created_at: '2026-12-16T00:00:00Z',
    updated_at: '2026-12-16T00:00:00Z',
    ...overrides,
  }
}

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response
}

function stubMatchMedia(desktop: boolean) {
  vi.stubGlobal(
    'matchMedia',
    vi.fn((query: string) => ({
      matches: desktop,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  )
}

interface FetchCall {
  url: string
  method: string
}

function stubHistoryFetch(logs: ReturnType<typeof makeLog>[]) {
  const calls: FetchCall[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      calls.push({ url, method })
      if (url.includes('/api/body/workout-logs') && method === 'DELETE') {
        return jsonResponse({}, 204)
      }
      if (url.includes('/api/body/workout-logs')) {
        const params = new URLSearchParams(url.split('?')[1] ?? '')
        const limit = Number(params.get('limit') ?? 10)
        const offset = Number(params.get('offset') ?? 0)
        return jsonResponse({ items: logs.slice(offset, offset + limit), total: logs.length })
      }
      if (url.includes('/api/body/food')) {
        return jsonResponse({ items: [], total: 0 })
      }
      return jsonResponse({ detail: 'not mocked' }, 404)
    }),
  )
  return calls
}

function renderPanel() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <HistoryPanel />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('HistoryPanel', () => {
  it('asks the server for 25 rows on desktop and shows count / duration in one column', async () => {
    stubMatchMedia(true)
    const calls = stubHistoryFetch([makeLog(1, { color_key: 'blue' })])
    renderPanel()

    expect(await screen.findByText('3 exercises / 15 min')).toBeInTheDocument()
    expect(calls.some((call) => call.url.includes('limit=25&offset=0'))).toBe(true)
    // The reps/seconds detail no longer crowds the summary cell, and there
    // is no separate Duration column any more.
    expect(screen.queryByText(/42 reps/)).not.toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: 'Duration' })).not.toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: 'Summary' })).toBeInTheDocument()
    // The workout cell carries its colour wash.
    expect(screen.getByText('Workout 1').closest('td')?.getAttribute('style')).toContain(
      'rgba(78, 127, 184, 0.15)',
    )
  })

  it('deletes a workout log from its edit modal in two clicks', async () => {
    const user = userEvent.setup()
    stubMatchMedia(true)
    const calls = stubHistoryFetch([makeLog(1)])
    renderPanel()

    await user.click(await screen.findByText('Workout 1'))
    const dialog = within(await screen.findByRole('dialog', { name: 'Edit workout log' }))
    await user.click(dialog.getByRole('button', { name: 'Delete' }))
    await user.click(dialog.getByRole('button', { name: 'Delete this workout log?' }))

    await waitFor(() =>
      expect(
        calls.some(
          (call) =>
            call.method === 'DELETE' && call.url.includes('/api/body/workout-logs/11111111'),
        ),
      ).toBe(true),
    )
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('loads 10 cards at a time on phones behind Load more', async () => {
    const user = userEvent.setup()
    stubMatchMedia(false)
    const logs = Array.from({ length: 12 }, (_, index) => makeLog(index + 1))
    const calls = stubHistoryFetch(logs)
    renderPanel()

    expect(await screen.findByText('Workout 1')).toBeInTheDocument()
    expect(screen.getByText('Workout 10')).toBeInTheDocument()
    expect(screen.queryByText('Workout 11')).not.toBeInTheDocument()
    expect(calls.some((call) => call.url.includes('limit=10&offset=0'))).toBe(true)
    expect(screen.queryByRole('table')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Load more' }))

    expect(await screen.findByText('Workout 12')).toBeInTheDocument()
    expect(calls.some((call) => call.url.includes('limit=10&offset=10'))).toBe(true)
    expect(screen.queryByRole('button', { name: 'Load more' })).not.toBeInTheDocument()
  })
})
