import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useUiStore } from '@/stores/ui-store'
import { FoodPanel } from './FoodPanel'

afterEach(() => {
  vi.unstubAllGlobals()
  useUiStore.setState({ agentPendingAt: null, agentPendingLabel: null, agentMessage: null })
})

function renderPanel() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <FoodPanel />
    </QueryClientProvider>,
  )
}

describe('FoodPanel', () => {
  it('clears the text only after the server confirms the save', async () => {
    const user = userEvent.setup()
    let requestBody: { eaten_from?: string; eaten_to?: string } | undefined
    vi.stubGlobal(
      'fetch',
      vi.fn(async (_input: unknown, init?: RequestInit) => {
        requestBody = init?.body ? JSON.parse(String(init.body)) : undefined
        return {
          ok: true,
          status: 201,
          json: async () => ({
            id: '11111111-1111-4111-8111-111111111111',
            eaten_from: '2026-12-16',
            eaten_to: '2026-12-16',
            raw_text: 'Eggs and toast',
            analysis_status: 'none',
            analysis: null,
            analysis_error: null,
            neuro_comment: null,
            analysis_started_at: null,
            created_by: 'user',
            created_at: '2026-12-16T00:00:00Z',
            updated_at: '2026-12-16T00:00:00Z',
          }),
        } as unknown as Response
      }),
    )
    renderPanel()

    const box = screen.getByLabelText('What did you eat?')
    await user.type(box, 'Eggs and toast')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Saved.')).toBeInTheDocument()
    await waitFor(() => expect(box).toHaveValue(''))
    // No period choice any more: the entry always covers today.
    const today = new Date()
    const pad = (n: number) => String(n).padStart(2, '0')
    const expected = `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`
    expect(requestBody?.eaten_from).toBe(expected)
    expect(requestBody?.eaten_to).toBe(expected)
    expect(screen.queryByLabelText('Period')).not.toBeInTheDocument()
  })

  it('keeps the typed text when the save fails', async () => {
    const user = userEvent.setup()
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          ({
            ok: false,
            status: 500,
            json: async () => ({ detail: 'boom' }),
          }) as unknown as Response,
      ),
    )
    renderPanel()

    const box = screen.getByLabelText('What did you eat?')
    await user.type(box, 'Eggs and toast')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(box).toHaveValue('Eggs and toast')
    expect(screen.queryByText('Saved.')).not.toBeInTheDocument()
  })

  it('opens the Neuro loader when the saved entry starts analyzing', async () => {
    const user = userEvent.setup()
    const entry = {
      id: '11111111-1111-4111-8111-111111111111',
      eaten_from: '2026-12-16',
      eaten_to: '2026-12-16',
      raw_text: 'Eggs and toast',
      analysis_status: 'pending',
      analysis: null,
      analysis_error: null,
      neuro_comment: null,
      analysis_started_at: '2026-12-16T10:00:00Z',
      created_by: 'user',
      created_at: '2026-12-16T10:00:00Z',
      updated_at: '2026-12-16T10:00:00Z',
    }
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          ({
            ok: true,
            status: 201,
            json: async () => entry,
          }) as unknown as Response,
      ),
    )
    renderPanel()

    const box = screen.getByLabelText('What did you eat?')
    await user.type(box, 'Eggs and toast')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      expect(useUiStore.getState().agentPendingAt).not.toBeNull()
      expect(useUiStore.getState().agentPendingLabel).toBe('Analyzing food')
    })
    expect(box).toHaveValue('')
    expect(screen.queryByText('Saved.')).not.toBeInTheDocument()
  })
})
