import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { BriefingPage } from './BriefingPage'

const PROPOSAL = {
  id: '11111111-1111-4111-8111-111111111111',
  domain: 'body',
  agent_id: '22222222-2222-4222-8222-222222222222',
  run_id: null,
  report_id: null,
  kind: 'workout_update',
  title: 'Upper body: 10 to 12 reps',
  rationale: 'Same reps across repeated sessions.',
  payload: {
    name: 'Upper body',
    environment: 'home',
    color_key: 'blue',
    icon_key: 'zap',
    is_timed: false,
    duration_sec: null,
    exercises: [
      {
        exercise_id: 'Pushups',
        mode: 'reps',
        sets: 3,
        reps: 12,
        duration_sec: null,
        weight_kg: null,
      },
    ],
  },
  base_template_id: '33333333-3333-4333-8333-333333333333',
  base_snapshot: {
    name: 'Upper body',
    environment: 'home',
    color_key: 'blue',
    icon_key: 'zap',
    is_timed: false,
    duration_sec: null,
    exercises: [
      {
        exercise_id: 'Pushups',
        name: 'Pushups',
        mode: 'reps',
        sets: 3,
        reps: 10,
        duration_sec: null,
        weight_kg: null,
      },
    ],
  },
  status: 'applied',
  decided_at: null,
  applied_resource_id: null,
  presented_at: null,
  created_at: '2026-12-16T00:00:00Z',
  updated_at: '2026-12-16T00:00:00Z',
}

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as unknown as Response
}

function stubFetch() {
  const calls: { url: string; method: string }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      calls.push({ url, method })
      if (url.includes('/api/proposals/') && method === 'POST') {
        return jsonResponse({
          ...PROPOSAL,
          status: url.includes('/accept') ? 'applied' : 'rejected',
        })
      }
      if (url.includes('/api/proposals')) {
        return jsonResponse([{ ...PROPOSAL, status: 'pending' }])
      }
      if (url.includes('/api/dashboard/events/seen')) {
        return jsonResponse({ seen: 1, count: 0 })
      }
      if (url.includes('/api/dashboard/briefing')) {
        return jsonResponse({
          agent: 'neuro',
          message: '- [body] A proposal is waiting in the Briefing.',
          suggestions: ['Upper body: 10 to 12 reps'],
          generatedAt: '2026-12-16T08:00:00Z',
          reportIds: [],
          proposalIds: [PROPOSAL.id],
          unseenCount: 1,
        })
      }
      return jsonResponse({ detail: 'not mocked' })
    }),
  )
  return calls
}

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <BriefingPage />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('BriefingPage', () => {
  it('opens the proposal detail modal from the card and accepts it there', async () => {
    const user = userEvent.setup()
    const calls = stubFetch()
    renderPage()

    const card = await screen.findByRole('button', { name: /Upper body: 10 to 12 reps/ })
    await user.click(card)

    const dialog = within(await screen.findByRole('dialog', { name: /Upper body: 10 to 12 reps/ }))
    expect(dialog.getByText(/Same reps across repeated sessions/)).toBeInTheDocument()
    expect(dialog.getAllByText(/Pushups/).length).toBeGreaterThan(0)
    expect(dialog.getByText(/3 × 10/)).toBeInTheDocument()
    expect(dialog.getByText(/3 × 12/)).toBeInTheDocument()

    await user.click(dialog.getByRole('button', { name: 'Accept' }))
    await waitFor(() =>
      expect(
        calls.some(
          (call) =>
            call.method === 'POST' && call.url.includes(`/api/proposals/${PROPOSAL.id}/accept`),
        ),
      ).toBe(true),
    )
  })

  it('marks briefing events seen once they are displayed', async () => {
    const calls = stubFetch()
    renderPage()

    expect(await screen.findByText(/A proposal is waiting/)).toBeInTheDocument()
    await waitFor(() =>
      expect(
        calls.some((call) => call.method === 'POST' && call.url.includes('/api/dashboard/events/seen')),
      ).toBe(true),
    )
  })
})
