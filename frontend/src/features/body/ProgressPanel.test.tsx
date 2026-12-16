import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ProgressPanel } from './ProgressPanel'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('ProgressPanel', () => {
  it('shows the comparison numbers and the agent focus sentence', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        ({
          ok: true,
          status: 200,
          json: async () => ({
            metric: 'workouts',
            unit: 'workouts',
            points: [
              { week_start: '2026-12-07', value: 2 },
              { week_start: '2026-12-14', value: 3 },
            ],
            comparison: { current: 5, previous: 4, change_pct: 25 },
            missing_duration: 0,
            focus: { note: 'Push volume is up for the third week.', agent: 'Body Coach' },
          }),
        }) as unknown as Response,
      ),
    )

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={queryClient}>
        <ProgressPanel />
      </QueryClientProvider>,
    )

    expect(await screen.findByText('Push volume is up for the third week.')).toBeInTheDocument()
    expect(screen.getByText(/\+25%/)).toBeInTheDocument()
    expect(screen.getByText(/Week of 7 Dec: 2 workouts/)).toBeInTheDocument()
  })

  it('asks for an exercise before requesting the best set', async () => {
    const fetchMock = vi.fn(
      async (_url: string) =>
        ({ ok: false, status: 500, json: async () => ({}) }) as unknown as Response,
    )
    vi.stubGlobal('fetch', fetchMock)
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={queryClient}>
        <ProgressPanel />
      </QueryClientProvider>,
    )

    await userEvent.selectOptions(screen.getByLabelText('Measure'), 'best_set')

    expect(await screen.findByText(/Choose an exercise/)).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => url.includes('metric=best_set'))).toBe(false)
  })
})
