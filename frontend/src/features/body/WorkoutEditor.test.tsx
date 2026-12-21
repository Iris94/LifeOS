import { useState } from 'react'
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

// The submit button lives in the Modal footer (like BodyPage renders it);
// this harness reproduces that wiring around the bare form.
function EditorHarness() {
  const [valid, setValid] = useState(false)
  return (
    <>
      <WorkoutEditor onClose={vi.fn()} onValidityChange={setValid} />
      <button type="submit" form="workout-editor-form" disabled={!valid}>
        Add workout
      </button>
    </>
  )
}

function renderEditor() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <EditorHarness />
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

  it('sends the picked color and icon with the template', async () => {
    const user = userEvent.setup()
    let postedBody: { color_key?: string | null; icon_key?: string | null } | undefined
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: unknown, init?: RequestInit) => {
        const url = String(input)
        if (url.includes('/api/body/exercises')) {
          return jsonResponse({ items: [PUSHUP_ITEM], total: 1, muscles: ['chest'] })
        }
        if (url.includes('/api/body/workouts') && (init?.method ?? 'GET') === 'POST') {
          postedBody = init?.body ? JSON.parse(String(init.body)) : undefined
          return jsonResponse({
            id: '11111111-1111-4111-8111-111111111111',
            name: 'Upper body',
            environment: 'home',
            color_key: 'blue',
            icon_key: 'flame',
            is_timed: false,
            duration_sec: null,
            exercises: [],
            created_by: 'user',
            created_at: '2026-12-16T00:00:00Z',
            updated_at: '2026-12-16T00:00:00Z',
            last_performed_on: null,
          })
        }
        return jsonResponse({ detail: 'not mocked' })
      }),
    )
    renderEditor()

    await user.type(screen.getByLabelText('Name'), 'Upper body')
    await user.click(await screen.findByRole('button', { name: /Pushups/ }))
    await user.click(screen.getByRole('button', { name: 'Steel' }))
    await user.click(screen.getByRole('button', { name: 'Flame' }))
    await user.click(screen.getByRole('button', { name: 'Add workout' }))

    await waitFor(() => expect(postedBody?.color_key).toBe('blue'))
    expect(postedBody?.icon_key).toBe('flame')
  })
})
