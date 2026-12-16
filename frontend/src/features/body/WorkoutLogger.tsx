import { useEffect, useState, type FormEvent } from 'react'
import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { toInputDate } from '@/lib/format'
import {
  useCreateLogMutation,
  useDeleteLogMutation,
  useUpdateLogMutation,
} from './api'
import type {
  LogBody,
  WorkoutLog,
  WorkoutTemplate,
} from './schemas'

interface LoggerSet {
  reps: string
  duration_sec: string
  weight_kg: string
}

interface LoggerExercise {
  exercise_id: string
  name: string
  mode: 'reps' | 'time'
  sets: LoggerSet[]
}

const emptySet = (): LoggerSet => ({ reps: '', duration_sec: '', weight_kg: '' })

function fromTemplate(template: WorkoutTemplate): LoggerExercise[] {
  return template.exercises.map((exercise) => ({
    exercise_id: exercise.exercise_id,
    name: exercise.name,
    mode: exercise.mode,
    sets: Array.from({ length: exercise.sets ?? 1 }, () => ({
      reps: exercise.reps?.toString() ?? '',
      duration_sec: exercise.duration_sec?.toString() ?? '',
      weight_kg: exercise.weight_kg?.toString() ?? '',
    })),
  }))
}

function fromLog(log: WorkoutLog): LoggerExercise[] {
  return log.exercises.map((exercise) => ({
    exercise_id: exercise.exercise_id,
    name: exercise.name,
    mode: exercise.mode,
    sets: exercise.sets.map((set) => ({
      reps: set.reps?.toString() ?? '',
      duration_sec: set.duration_sec?.toString() ?? '',
      weight_kg: set.weight_kg?.toString() ?? '',
    })),
  }))
}

function parseIntInRange(value: string, min: number, max: number): number | null {
  const parsed = Number.parseInt(value, 10)
  if (!Number.isInteger(parsed) || String(parsed) !== value.trim()) return null
  return parsed >= min && parsed <= max ? parsed : null
}

interface WorkoutLoggerProps {
  /** Logging a template workout; or edit an existing log with `log`. */
  template?: WorkoutTemplate
  log?: WorkoutLog
  onClose: () => void
  onDirtyChange?: (dirty: boolean) => void
  onPendingChange?: (pending: boolean) => void
  onValidityChange?: (valid: boolean) => void
}

/**
 * Logs a workout against its template (or edits a past log): the exercises
 * come from the template and can only have their per-set numbers changed —
 * sets can be added or removed, exercises cannot. The submit button lives
 * in the modal footer and points at this form by id. All-zero sets mean the
 * exercise was skipped.
 */
export function WorkoutLogger({
  template,
  log,
  onClose,
  onDirtyChange,
  onPendingChange,
  onValidityChange,
}: WorkoutLoggerProps) {
  const createMutation = useCreateLogMutation(template?.id)
  const updateMutation = useUpdateLogMutation()
  const deleteMutation = useDeleteLogMutation()
  const timed = template?.is_timed ?? log?.is_timed ?? false
  const [today] = useState(() => toInputDate(new Date()))

  const [date, setDate] = useState(log?.performed_on ?? today)
  const [durationMin, setDurationMin] = useState(() => {
    const seconds = log?.duration_sec ?? template?.duration_sec ?? null
    return seconds !== null ? String(Math.round(seconds / 60)) : ''
  })
  const [notes, setNotes] = useState(log?.notes ?? '')
  const [exercises, setExercises] = useState<LoggerExercise[]>(() =>
    log ? fromLog(log) : template ? fromTemplate(template) : [],
  )

  const pending =
    createMutation.isPending || updateMutation.isPending || deleteMutation.isPending
  const saveError = log ? updateMutation.error : createMutation.error

  const durationMinutes = parseIntInRange(durationMin, 1, 1440)
  const setsValid = exercises.every((exercise) =>
    exercise.sets.every((set) => {
      if (timed) return true
      const mainValue =
        exercise.mode === 'reps'
          ? parseIntInRange(set.reps, 0, 1000)
          : parseIntInRange(set.duration_sec, 0, 86400)
      if (mainValue === null) return false
      if (set.weight_kg.trim() === '') return true
      const weight = Number(set.weight_kg)
      return Number.isFinite(weight) && weight >= 0 && weight <= 500
    }),
  )
  const valid =
    date !== '' &&
    date <= today &&
    (!timed || durationMinutes !== null) &&
    exercises.length > 0 &&
    setsValid

  const initialSnapshot = JSON.stringify({
    date: log?.performed_on ?? today,
    durationMin:
      log?.duration_sec ?? template?.duration_sec
        ? String(Math.round((log?.duration_sec ?? template?.duration_sec ?? 0) / 60))
        : '',
    notes: log?.notes ?? '',
    exercises: log ? fromLog(log) : template ? fromTemplate(template) : [],
  })
  const currentSnapshot = JSON.stringify({ date, durationMin, notes, exercises })

  useEffect(() => {
    onDirtyChange?.(currentSnapshot !== initialSnapshot)
  }, [currentSnapshot, initialSnapshot, onDirtyChange])

  useEffect(() => {
    onPendingChange?.(pending)
  }, [pending, onPendingChange])

  useEffect(() => {
    onValidityChange?.(valid)
  }, [valid, onValidityChange])

  const isSkipped = (exercise: LoggerExercise) =>
    exercise.sets.every((set) =>
      exercise.mode === 'reps'
        ? set.reps.trim() === '0'
        : set.duration_sec.trim() === '0',
    )

  const updateSet = (exerciseIndex: number, setIndex: number, patch: Partial<LoggerSet>) => {
    setExercises((previous) =>
      previous.map((exercise, position) =>
        position === exerciseIndex
          ? {
              ...exercise,
              sets: exercise.sets.map((set, setPosition) =>
                setPosition === setIndex ? { ...set, ...patch } : set,
              ),
            }
          : exercise,
      ),
    )
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (pending || !valid) return

    const body: LogBody = {
      performed_on: date,
      duration_sec:
        durationMin.trim() === '' || durationMinutes === null
          ? null
          : durationMinutes * 60,
      notes: notes.trim() === '' ? null : notes,
      exercises: exercises.map((exercise) => ({
        exercise_id: exercise.exercise_id,
        sets: exercise.sets.map((set) => ({
          reps:
            exercise.mode === 'reps' ? parseIntInRange(set.reps, 0, 1000) : null,
          duration_sec:
            exercise.mode === 'time'
              ? parseIntInRange(set.duration_sec, 0, 86400)
              : null,
          weight_kg: set.weight_kg.trim() === '' ? null : Number(set.weight_kg),
        })),
      })),
    }

    try {
      if (log) {
        await updateMutation.mutateAsync({ id: log.id, body })
      } else {
        await createMutation.mutateAsync(body)
      }
      onClose()
    } catch {
      // saveError renders the message; the entered values stay.
    }
  }

  return (
    <form
      id="workout-logger-form"
      aria-label={log ? 'Edit workout log' : 'Log workout'}
      onSubmit={(event) => void handleSubmit(event)}
    >
      <fieldset disabled={pending} className="flex flex-col gap-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <label className="field-label">
            Date
            <Input
              type="date"
              max={today}
              value={date}
              onChange={(event) => setDate(event.target.value)}
            />
          </label>
          <label className="field-label">
            Duration (min){timed ? '' : ' (optional)'}
            <Input
              type="number"
              min={1}
              max={1440}
              value={durationMin}
              onChange={(event) => setDurationMin(event.target.value)}
              placeholder={timed ? '30' : ''}
            />
          </label>
        </div>

        {exercises.map((exercise, exerciseIndex) => (
          <div
            key={`${exercise.exercise_id}-${exerciseIndex}`}
            className="rounded-[10px] border border-(--edge) p-3"
          >
            <div className="mb-2 flex items-center gap-2">
              <p className="min-w-0 truncate text-sm font-semibold text-(--text)">
                {exercise.name}
              </p>
              {!timed && isSkipped(exercise) && (
                <span className="shrink-0 font-mono text-[11px] text-(--gold-text)">
                  skipped
                </span>
              )}
            </div>

            {!timed && (
              <div className="flex flex-col gap-2">
                {exercise.sets.map((set, setIndex) => (
                  <div key={setIndex} className="flex items-end gap-2">
                    <span className="pb-2.5 font-mono text-[11px] text-(--text-muted)">
                      {setIndex + 1}
                    </span>
                    {exercise.mode === 'reps' ? (
                      <label className="field-label flex-1">
                        Reps
                        <Input
                          type="number"
                          min={0}
                          max={1000}
                          value={set.reps}
                          onChange={(event) =>
                            updateSet(exerciseIndex, setIndex, { reps: event.target.value })
                          }
                        />
                      </label>
                    ) : (
                      <label className="field-label flex-1">
                        Seconds
                        <Input
                          type="number"
                          min={0}
                          max={86400}
                          value={set.duration_sec}
                          onChange={(event) =>
                            updateSet(exerciseIndex, setIndex, {
                              duration_sec: event.target.value,
                            })
                          }
                        />
                      </label>
                    )}
                    <label className="field-label flex-1">
                      Weight (kg)
                      <Input
                        type="number"
                        min={0}
                        max={500}
                        step="any"
                        value={set.weight_kg}
                        onChange={(event) =>
                          updateSet(exerciseIndex, setIndex, {
                            weight_kg: event.target.value,
                          })
                        }
                      />
                    </label>
                    {exercise.sets.length > 1 && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon-sm"
                        className="mb-0.5 shrink-0"
                        aria-label={`Remove set ${setIndex + 1} from ${exercise.name}`}
                        onClick={() =>
                          setExercises((previous) =>
                            previous.map((entry, position) =>
                              position === exerciseIndex
                                ? {
                                    ...entry,
                                    sets: entry.sets.filter(
                                      (_, setPosition) => setPosition !== setIndex,
                                    ),
                                  }
                                : entry,
                            ),
                          )
                        }
                      >
                        <X />
                      </Button>
                    )}
                  </div>
                ))}
                {exercise.sets.length < 20 && (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    className="self-start"
                    onClick={() =>
                      setExercises((previous) =>
                        previous.map((entry, position) =>
                          position === exerciseIndex
                            ? { ...entry, sets: [...entry.sets, emptySet()] }
                            : entry,
                        ),
                      )
                    }
                  >
                    Add set
                  </Button>
                )}
              </div>
            )}
          </div>
        ))}

        <label className="field-label">
          Notes (optional)
          <Textarea
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            maxLength={2000}
            placeholder="How it went…"
          />
        </label>
        <p className="-mt-2 text-right text-xs text-(--text-muted)">
          {notes.length.toLocaleString()} / 2,000
        </p>

        {saveError && (
          <p role="alert" className="text-sm text-(--gold-text)">
            Could not save the workout ({saveError.message}). Your entries stay as typed.
          </p>
        )}
        {deleteMutation.isError && (
          <p role="alert" className="text-sm text-(--gold-text)">
            Could not delete the log ({deleteMutation.error.message}).
          </p>
        )}

        {log && (
          <div>
            <ConfirmButton
              variant="ghost"
              className="text-(--gold-text)"
              confirmLabel="Delete this workout log?"
              disabled={pending}
              onConfirm={() => {
                void deleteMutation.mutateAsync(log.id).then(onClose, () => {})
              }}
            >
              Delete log
            </ConfirmButton>
          </div>
        )}
      </fieldset>
    </form>
  )
}
