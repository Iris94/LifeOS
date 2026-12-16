import { Plus } from 'lucide-react'
import { CardButton } from '@/components/widgets/CardButton'
import { formatDayMonth } from '@/lib/format'
import { ENVIRONMENT_LABELS, type WorkoutTemplate } from './schemas'

interface WorkoutGridProps {
  templates: WorkoutTemplate[]
  onAdd: () => void
  onOpen: (template: WorkoutTemplate) => void
}

function summary(template: WorkoutTemplate): string {
  if (template.is_timed && template.duration_sec !== null) {
    return `${Math.round(template.duration_sec / 60)} min`
  }
  const count = template.exercises.length
  return `${count} ${count === 1 ? 'exercise' : 'exercises'}`
}

/**
 * The workout cards, newest first (the API orders them): at most four in a
 * row via .card-grid-4. The dashed + card is always last, even with no
 * workouts yet. Each card is one button opening the workout modal.
 */
export function WorkoutGrid({ templates, onAdd, onOpen }: WorkoutGridProps) {
  return (
    <div className="card-grid-4">
      {templates.map((template) => (
        <CardButton key={template.id} onClick={() => onOpen(template)}>
          <span className="block truncate font-heading text-base font-semibold tracking-[0.02em] text-(--text)">
            {template.name}
          </span>
          <span className="mt-1 block text-xs text-(--text-muted)">
            {ENVIRONMENT_LABELS[template.environment]} • {summary(template)}
          </span>
          <span className="mt-3 block text-sm text-(--text)">
            {template.exercises.slice(0, 3).map((exercise, index) => (
              <span key={`${exercise.exercise_id}-${index}`} className="block truncate">
                {exercise.name}
                {exercise.sets !== null && exercise.reps !== null
                  ? ` — ${exercise.sets} × ${exercise.reps}`
                  : ''}
                {exercise.sets !== null && exercise.duration_sec !== null
                  ? ` — ${exercise.sets} × ${exercise.duration_sec}s`
                  : ''}
              </span>
            ))}
            {template.exercises.length > 3 && (
              <span className="block text-(--text-muted)">
                +{template.exercises.length - 3} more
              </span>
            )}
          </span>
          <span className="mt-auto block pt-3 text-xs text-(--text-muted)">
            {template.last_performed_on
              ? `Last done: ${formatDayMonth(template.last_performed_on)}`
              : 'Not done yet'}
          </span>
        </CardButton>
      ))}

      <CardButton
        aria-label="Add workout"
        onClick={onAdd}
        className="min-h-40 items-center justify-center border-dashed text-(--gold)"
      >
        <Plus aria-hidden="true" className="size-8" />
      </CardButton>
    </div>
  )
}
