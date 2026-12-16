import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { WorkoutEditor } from './WorkoutEditor'

const PUSHUP_ITEM = {
  id: 'Pushups',
  name: 'Pushups',
  muscle: 'chest',
  muscles: ['chest'],
  equipment: 'body only',
  image_url: null,
}

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as unknown as Response
}

afterEach(() => {
  vi.unstubAllGlobals()
})

function stubExercises() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown) => {
      const url = String(input)
      if (url.includes('/api/body/exercises')) {
        return jsonResponse({ items: [PUSHUP_ITEM], total: 1, muscles: ['chest'] })
      }
      return jsonResponse({ detail: 'not mocked' })
    }),
  )
}

function renderEditor() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <WorkoutEditor onClose={vi.fn()} />
    </QueryClientProvider>,
  )
}

describe('WorkoutEditor', () => {
  it('hides sets and reps while timed mode is on, and brings them back untouched', async () => {
    const user = userEvent.setup()
    stubExercises()
    renderEditor()

    await user.click(await screen.findByRole('button', { name: /Pushups/ }))
    expect(await screen.findByLabelText('Sets')).toHaveValue(3)
    expect(screen.getByLabelText('Reps')).toHaveValue(10)

    await user.click(screen.getByLabelText(/Timed workout/))
    await waitFor(() => expect(screen.queryByLabelText('Sets')).not.toBeInTheDocument())
    expect(screen.queryByLabelText('Reps')).not.toBeInTheDocument()

    await user.click(screen.getByLabelText(/Timed workout/))
    expect(await screen.findByLabelText('Sets')).toHaveValue(3)
    expect(screen.getByLabelText('Reps')).toHaveValue(10)
  })
})
