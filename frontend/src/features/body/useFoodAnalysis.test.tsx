import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, expect, it, vi } from 'vitest'
import { useUiStore } from '@/stores/ui-store'
import type { FoodEntry } from './schemas'
import { useFollowFoodAnalysis, useFoodAnalysisWatcher } from './useFoodAnalysis'

const done: FoodEntry = {
  id: 'entry-1',
  eaten_from: '2026-12-16',
  eaten_to: '2026-12-16',
  raw_text: 'Eggs',
  analysis_status: 'done',
  analysis: null,
  analysis_error: null,
  neuro_comment: 'New comment',
  clarification: null,
  analysis_started_at: '2026-12-16T10:00:00Z',
  created_by: 'user',
  created_at: '2026-12-16T10:00:00Z',
  updated_at: '2026-12-16T10:00:00Z',
}
const pending: FoodEntry = { ...done, analysis_status: 'pending', neuro_comment: null }

function setup(response: () => { status: number; body: unknown }) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => {
      const { status, body } = response()
      return { ok: status < 400, status, json: async () => body } as unknown as Response
    }),
  )
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  // The result of an earlier analysis of the same entry is still cached.
  queryClient.setQueryData(['body-food-entry', 'entry-1'], {
    ...done,
    neuro_comment: 'Old comment',
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return renderHook(
    () => {
      useFoodAnalysisWatcher()
      return useFollowFoodAnalysis()
    },
    { wrapper },
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
  useUiStore.setState({
    agentPendingAt: null,
    agentMessage: null,
    watchedFoodId: null,
    watchedFoodGeneration: null,
  })
})

it('ignores a stale generation resolve in favour of the newest request', () => {
  const { beginAgentReply, setAgentMessage } = useUiStore.getState()
  const first = beginAgentReply('Analyzing food')
  const second = beginAgentReply('Analyzing food again')
  expect(second).toBeGreaterThan(first)

  act(() => setAgentMessage('Stale comment', first))
  expect(useUiStore.getState().agentMessage).toBeNull()
  expect(useUiStore.getState().agentPendingAt).not.toBeNull()

  act(() => setAgentMessage('Fresh comment', second))
  expect(useUiStore.getState().agentMessage).toBe('Fresh comment')
  expect(useUiStore.getState().agentPendingAt).toBeNull()
})

it('waits for the new comment instead of repeating the cached one', async () => {
  let answer: FoodEntry = pending
  const { result } = setup(() => ({ status: 200, body: answer }))

  act(() => result.current(pending))
  expect(useUiStore.getState().agentMessage).toBeNull()
  expect(useUiStore.getState().agentPendingAt).not.toBeNull()

  answer = done
  await waitFor(() => expect(useUiStore.getState().agentMessage).toBe('New comment'), {
    timeout: 4000,
  })
  expect(useUiStore.getState().agentPendingAt).toBeNull()
  expect(useUiStore.getState().watchedFoodId).toBeNull()
})

it('stops waiting when the entry no longer exists', async () => {
  const { result } = setup(() => ({ status: 404, body: { detail: 'Food entry not found' } }))

  act(() => result.current(pending))
  await waitFor(() => expect(useUiStore.getState().agentPendingAt).toBeNull(), { timeout: 4000 })
  expect(useUiStore.getState().watchedFoodId).toBeNull()
})
