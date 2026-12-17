import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { WorkoutGrid } from './WorkoutGrid'
import type { WorkoutTemplate } from './schemas'

function template(overrides: Partial<WorkoutTemplate>): WorkoutTemplate {
  return {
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
        sets: 3,
        reps: 12,
        duration_sec: null,
        weight_kg: null,
      },
    ],
    created_by: 'user',
    created_at: '2026-12-16T00:00:00Z',
    updated_at: '2026-12-16T00:00:00Z',
    last_performed_on: null,
    ...overrides,
  }
}

describe('WorkoutGrid', () => {
  it('puts the add card last, also when there are no workouts', () => {
    const { rerender } = render(<WorkoutGrid templates={[]} onAdd={vi.fn()} onOpen={vi.fn()} />)
    let buttons = screen.getAllByRole('button')
    expect(buttons[buttons.length - 1].getAttribute('aria-label')).toBe('Add workout')

    rerender(<WorkoutGrid templates={[template({})]} onAdd={vi.fn()} onOpen={vi.fn()} />)
    buttons = screen.getAllByRole('button')
    expect(buttons[buttons.length - 1].getAttribute('aria-label')).toBe('Add workout')
  })

  it('shows the environment, first exercises and last-done state', () => {
    render(
      <WorkoutGrid
        templates={[
          template({
            last_performed_on: '2026-12-14',
            exercises: [
              {
                exercise_id: 'A',
                name: 'Alpha',
                mode: 'reps',
                sets: 3,
                reps: 10,
                duration_sec: null,
                weight_kg: null,
              },
              {
                exercise_id: 'B',
                name: 'Beta',
                mode: 'reps',
                sets: 3,
                reps: 10,
                duration_sec: null,
                weight_kg: null,
              },
              {
                exercise_id: 'C',
                name: 'Gamma',
                mode: 'reps',
                sets: 3,
                reps: 10,
                duration_sec: null,
                weight_kg: null,
              },
              {
                exercise_id: 'D',
                name: 'Delta',
                mode: 'reps',
                sets: 3,
                reps: 10,
                duration_sec: null,
                weight_kg: null,
              },
            ],
          }),
          template({
            id: '22222222-2222-4222-8222-222222222222',
            name: 'Cardio',
            environment: 'calisthenics',
            is_timed: true,
            duration_sec: 1800,
            exercises: [
              {
                exercise_id: 'Rope_Jumping',
                name: 'Rope Jumping',
                mode: 'reps',
                sets: null,
                reps: null,
                duration_sec: null,
                weight_kg: null,
              },
            ],
          }),
        ]}
        onAdd={vi.fn()}
        onOpen={vi.fn()}
      />,
    )

    expect(screen.getByText(/Home • 4 exercises/)).toBeInTheDocument()
    expect(screen.getByText('+1 more')).toBeInTheDocument()
    expect(screen.getByText('Last done: 14 Dec')).toBeInTheDocument()
    expect(screen.getByText(/Calisthenics • 30 min/)).toBeInTheDocument()
    expect(screen.getByText('Not done yet')).toBeInTheDocument()
  })

  it('washes the card with its colour and shows its icon by the title', () => {
    render(
      <WorkoutGrid
        templates={[template({ color_key: 'blue', icon_key: 'zap' })]}
        onAdd={vi.fn()}
        onOpen={vi.fn()}
      />,
    )

    const card = screen.getByRole('button', { name: /Upper body/ })
    expect(card.getAttribute('style')).toContain('rgba(78, 127, 184, 0.18)')
    expect(card.querySelector('svg')).not.toBeNull()
  })
})
