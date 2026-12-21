import { CardButton } from '@/components/widgets/CardButton'
import { AddCardButton } from '@/components/widgets/AddCardButton'
import { formatDayMonth } from '@/lib/format'
import { ENVIRONMENT_LABELS, type WorkoutTemplate } from './schemas'
import { WORKOUT_ICONS, workoutCardStyle, workoutColorValue } from './workoutAppearance'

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
 * The workout cards, newest first (the API orders them): laid out by
 * .button-card-grid. The AddCardButton is always first, so creating a
 * workout is one tap away regardless of how many templates exist.
 * Each card is one button opening the workout modal, marked with its
 * colour and showing its icon at the far end of the title row.
 */
export function WorkoutGrid({ templates, onAdd, onOpen }: WorkoutGridProps) {
  return (
    <div className="button-card-grid">
      <AddCardButton title="Add workout" onClick={onAdd} />
      {templates.map((template) => {
        const Icon = template.icon_key ? WORKOUT_ICONS[template.icon_key] : null
        const tint = workoutColorValue(template.color_key)
        return (
          <CardButton
            key={template.id}
            onClick={() => onOpen(template)}
            style={workoutCardStyle(template.color_key)}
          >
            <span className="flex items-start justify-between gap-2">
              <span className="font-heading min-w-0 truncate text-base font-semibold tracking-[0.02em] text-text">
                {template.name}
              </span>
              {Icon && (
                <Icon
                  aria-hidden="true"
                  className="mt-0.5 size-5 shrink-0"
                  style={{ color: tint ?? 'var(--gold)' }}
                />
              )}
            </span>
            <span className="mt-1 block text-xs text-text-muted">
              {ENVIRONMENT_LABELS[template.environment]} • {summary(template)}
            </span>
            <span className="mt-3 block text-sm text-text">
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
                <span className="block text-text-muted">
                  +{template.exercises.length - 3} more
                </span>
              )}
            </span>
            <span className="mt-auto block pt-3 text-xs text-text-muted">
              {template.last_performed_on
                ? `Last done: ${formatDayMonth(template.last_performed_on)}`
                : 'Not done yet'}
            </span>
          </CardButton>
        )
      })}
    </div>
  )
}
