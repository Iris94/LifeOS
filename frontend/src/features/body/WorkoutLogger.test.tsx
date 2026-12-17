import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { WorkoutLogger } from './WorkoutLogger'
import type { WorkoutTemplate } from './schemas'

const TEMPLATE: WorkoutTemplate = {
  id: '11111111-1111-4111-8111-111111111111',
  name: 'Upper body',
  environment: 'home',
  color_key: null,
  icon_key: null,
  is_timed: false,
  duration_sec: null,
  exercises: [
    {
      exercise_id: 'Pushups',
      name: 'Pushups',
      mode: 'reps',
      sets: 2,
      reps: 12,
      duration_sec: null,
      weight_kg: null,
    },
    {
      exercise_id: 'Squats',
      name: 'Squats',
      mode: 'reps',
      sets: 1,
      reps: 10,
      duration_sec: null,
      weight_kg: 20,
    },
  ],
  created_by: 'user',
  created_at: '2026-12-16T00:00:00Z',
  updated_at: '2026-12-16T00:00:00Z',
  last_performed_on: null,
}

function jsonResponse(body: unknown, status = 201): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('WorkoutLogger', () => {
  it('changes only set numbers, never the exercise list', async () => {
    const user = userEvent.setup()
    const onClose = vi.fn()
    const fetchMock = vi.fn(async () =>
      jsonResponse({
        ...TEMPLATE,
        id: '22222222-2222-4222-8222-222222222222',
        template_id: TEMPLATE.id,
        workout_name: TEMPLATE.name,
        performed_on: '2026-12-16',
        duration_sec: null,
        notes: null,
        exercises: TEMPLATE.exercises.map((exercise) => ({
          exercise_id: exercise.exercise_id,
          name: exercise.name,
          mode: exercise.mode,
          sets:
            exercise.sets !== null
              ? Array(exercise.sets).fill({ reps: 15, duration_sec: null, weight_kg: null })
              : [],
        })),
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={queryClient}>
        <WorkoutLogger template={TEMPLATE} onClose={onClose} />
        <button type="submit" form="workout-logger-form">
          Log workout
        </button>
      </QueryClientProvider>,
    )

    expect(screen.getByText('Pushups')).toBeInTheDocument()
    expect(screen.getByText('Squats')).toBeInTheDocument()
    // No way to add, remove or replace an exercise — only sets.
    expect(screen.queryByRole('button', { name: /remove Pushups/i })).not.toBeInTheDocument()
    expect(screen.queryByLabelText(/search exercises/i)).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Add set' })).toHaveLength(2)

    const firstReps = screen.getAllByLabelText('Reps')[0]
    await user.clear(firstReps)
    await user.type(firstReps, '15')

    await user.click(screen.getByRole('button', { name: 'Log workout' }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalled())
    const [, init] = fetchMock.mock.calls[0] as unknown as [unknown, RequestInit]
    const body = JSON.parse(String(init?.body))
    expect(body.exercises.map((entry: { exercise_id: string }) => entry.exercise_id)).toEqual([
      'Pushups',
      'Squats',
    ])
    expect(body.exercises[0].sets[0].reps).toBe(15)
    await waitFor(() => expect(onClose).toHaveBeenCalled())
  })
})
