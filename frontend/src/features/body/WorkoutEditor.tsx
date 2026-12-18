import { useEffect, useState, type FormEvent } from 'react'
import { ArrowDown, ArrowUp, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { SegmentedPill } from '@/components/ui/segmented-pill'
import { Select } from '@/components/ui/select'
import { cn } from '@/lib/utils'
import { useCreateTemplateMutation, useUpdateTemplateMutation } from './api'
import { ExercisePicker } from './ExercisePicker'
import {
  ENVIRONMENT_LABELS,
  type ExerciseMode,
  type ExerciseSearchItem,
  type TemplateBody,
  type WorkoutColor,
  type WorkoutEnvironment,
  type WorkoutIcon,
  type WorkoutTemplate,
} from './schemas'
import { WORKOUT_COLOR_OPTIONS, WORKOUT_ICON_OPTIONS } from './workoutAppearance'
import { InlineError } from '@/components/feedback/InlineError'

interface EditorExercise {
  exercise_id: string
  name: string
  mode: ExerciseMode
  sets: string
  reps: string
  duration_sec: string
  weight_kg: string
}

const ENVIRONMENTS = Object.keys(ENVIRONMENT_LABELS) as WorkoutEnvironment[]

function toEditorExercise(exercise: WorkoutTemplate['exercises'][number]): EditorExercise {
  return {
    exercise_id: exercise.exercise_id,
    name: exercise.name,
    mode: exercise.mode,
    sets: exercise.sets?.toString() ?? '',
    reps: exercise.reps?.toString() ?? '',
    duration_sec: exercise.duration_sec?.toString() ?? '',
    weight_kg: exercise.weight_kg?.toString() ?? '',
  }
}

function parseIntInRange(value: string, min: number, max: number): number | null {
  const parsed = Number.parseInt(value, 10)
  if (!Number.isInteger(parsed) || String(parsed) !== value.trim()) return null
  return parsed >= min && parsed <= max ? parsed : null
}

interface WorkoutEditorProps {
  /** The template being edited; without it the form creates a new one. */
  template?: WorkoutTemplate
  onClose: () => void
  /** Reports unsaved changes so the modal can guard its backdrop. */
  onDirtyChange?: (dirty: boolean) => void
  /** Reports saving so the modal can block closing and show its loader. */
  onPendingChange?: (pending: boolean) => void
}

/**
 * Creates or edits a workout template in place (inside the Modal): name,
 * environment, an optional timed whole-workout mode, and the exercise list
 * picked from the catalogue. Toggling timed mode only hides the set/rep
 * fields — the entered values stay until the workout is saved.
 */
export function WorkoutEditor({
  template,
  onClose,
  onDirtyChange,
  onPendingChange,
}: WorkoutEditorProps) {
  const createMutation = useCreateTemplateMutation()
  const updateMutation = useUpdateTemplateMutation()
  const [name, setName] = useState(template?.name ?? '')
  const [environment, setEnvironment] = useState<WorkoutEnvironment>(
    template?.environment ?? 'home',
  )
  const [timed, setTimed] = useState(template?.is_timed ?? false)
  const [durationMin, setDurationMin] = useState(
    template?.duration_sec ? String(Math.round(template.duration_sec / 60)) : '',
  )
  const [colorKey, setColorKey] = useState<WorkoutColor | null>(template?.color_key ?? null)
  const [iconKey, setIconKey] = useState<WorkoutIcon | null>(template?.icon_key ?? null)
  const [exercises, setExercises] = useState<EditorExercise[]>(
    template?.exercises.map(toEditorExercise) ?? [],
  )

  const pending = createMutation.isPending || updateMutation.isPending
  const saveError = template ? updateMutation.error : createMutation.error

  const initialSnapshot = JSON.stringify({
    name: template?.name ?? '',
    environment: template?.environment ?? 'home',
    colorKey: template?.color_key ?? null,
    iconKey: template?.icon_key ?? null,
    timed: template?.is_timed ?? false,
    durationMin: template?.duration_sec ? String(Math.round(template.duration_sec / 60)) : '',
    exercises: template?.exercises.map(toEditorExercise) ?? [],
  })
  const currentSnapshot = JSON.stringify({
    name,
    environment,
    colorKey,
    iconKey,
    timed,
    durationMin,
    exercises,
  })

  useEffect(() => {
    onDirtyChange?.(currentSnapshot !== initialSnapshot)
  }, [currentSnapshot, initialSnapshot, onDirtyChange])

  useEffect(() => {
    onPendingChange?.(pending)
  }, [pending, onPendingChange])

  const durationMinutes = parseIntInRange(durationMin, 1, 1440)
  const exercisesValid = exercises.every((exercise) => {
    if (timed) return true
    if (parseIntInRange(exercise.sets, 1, 20) === null) return false
    if (exercise.mode === 'reps') {
      if (parseIntInRange(exercise.reps, 1, 1000) === null) return false
    } else if (parseIntInRange(exercise.duration_sec, 1, 86400) === null) {
      return false
    }
    if (exercise.weight_kg.trim() === '') return true
    const weight = Number(exercise.weight_kg)
    return Number.isFinite(weight) && weight >= 0 && weight <= 500
  })
  const incomplete =
    !name.trim() ||
    exercises.length === 0 ||
    exercises.length > 30 ||
    (timed && durationMinutes === null) ||
    !exercisesValid

  const addExercise = (exercise: ExerciseSearchItem) => {
    setExercises((previous) => [
      ...previous,
      {
        exercise_id: exercise.id,
        name: exercise.name,
        mode: 'reps',
        sets: '3',
        reps: '10',
        duration_sec: '',
        weight_kg: '',
      },
    ])
  }

  const moveExercise = (index: number, direction: -1 | 1) => {
    setExercises((previous) => {
      const target = index + direction
      if (target < 0 || target >= previous.length) return previous
      const next = [...previous]
      const [moved] = next.splice(index, 1)
      next.splice(target, 0, moved)
      return next
    })
  }

  const updateExercise = (index: number, patch: Partial<EditorExercise>) => {
    setExercises((previous) =>
      previous.map((exercise, position) =>
        position === index ? { ...exercise, ...patch } : exercise,
      ),
    )
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (pending || incomplete) return

    const body: TemplateBody = {
      name: name.trim(),
      environment,
      color_key: colorKey,
      icon_key: iconKey,
      is_timed: timed,
      duration_sec: timed && durationMinutes !== null ? durationMinutes * 60 : null,
      exercises: exercises.map((exercise) => ({
        exercise_id: exercise.exercise_id,
        mode: exercise.mode,
        sets: timed ? null : parseIntInRange(exercise.sets, 1, 20),
        reps: timed || exercise.mode !== 'reps' ? null : parseIntInRange(exercise.reps, 1, 1000),
        duration_sec:
          timed || exercise.mode !== 'time'
            ? null
            : parseIntInRange(exercise.duration_sec, 1, 86400),
        weight_kg: timed || exercise.weight_kg.trim() === '' ? null : Number(exercise.weight_kg),
      })),
    }

    try {
      if (template) {
        await updateMutation.mutateAsync({ id: template.id, body })
      } else {
        await createMutation.mutateAsync(body)
      }
      onClose()
    } catch {
      // saveError renders the message; the entered values stay.
    }
  }

  return (
    <div className="relative">
      <form
        aria-label={template ? 'Edit workout' : 'Add workout'}
        onSubmit={(event) => void handleSubmit(event)}
      >
        <fieldset disabled={pending} className="flex flex-col gap-4">
          <div className="grid gap-6 laptop:grid-cols-[19rem_minmax(0,1fr)]">
            <div className="flex min-w-0 flex-col gap-4">
              <label className="field-label">
                Name
                <Input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="Upper body"
                  autoComplete="off"
                />
              </label>

              <div className="flex flex-col gap-1.5">
                <span
                  className="text-[13px] font-medium text-text"
                  id="workout-environment-label"
                >
                  Environment
                </span>
                <SegmentedPill
                  options={ENVIRONMENTS.map((value) => ({
                    value,
                    label: ENVIRONMENT_LABELS[value],
                  }))}
                  value={environment}
                  onChange={setEnvironment}
                  ariaLabelledBy="workout-environment-label"
                  className="w-full max-w-80"
                />
              </div>

              <label className="flex items-center gap-3">
                <input
                  type="checkbox"
                  checked={timed}
                  onChange={(event) => setTimed(event.target.checked)}
                  className="size-5 shrink-0 accent-gold"
                />
                <span className="text-sm font-medium text-text">Timed workout</span>
              </label>
              {timed && (
                <label className="field-label">
                  Duration (min)
                  <Input
                    type="number"
                    min={1}
                    max={1440}
                    value={durationMin}
                    onChange={(event) => setDurationMin(event.target.value)}
                    placeholder="30"
                  />
                </label>
              )}

              <div className="flex flex-col gap-1.5">
                <span className="text-[13px] font-medium text-text" id="workout-color-label">
                  Color
                </span>
                <div
                  role="group"
                  aria-labelledby="workout-color-label"
                  className="flex flex-wrap gap-2"
                >
                  <button
                    type="button"
                    aria-label="No color"
                    aria-pressed={colorKey === null}
                    title="No color"
                    onClick={() => setColorKey(null)}
                    className={cn(
                      'flex size-7 items-center justify-center rounded-full border border-edge bg-secondary text-text-muted transition-colors hover:bg-secondary-hover',
                      colorKey === null && 'outline-2 outline-offset-2 outline-gold',
                    )}
                  >
                    <X aria-hidden="true" className="size-3.5" />
                  </button>
                  {WORKOUT_COLOR_OPTIONS.map(({ key, label, hex }) => {
                    const pressed = colorKey === key
                    return (
                      <button
                        key={key}
                        type="button"
                        aria-label={label}
                        aria-pressed={pressed}
                        title={label}
                        onClick={() => setColorKey(pressed ? null : key)}
                        style={{ backgroundColor: hex }}
                        className={cn(
                          'size-7 rounded-full transition-transform hover:scale-105',
                          pressed && 'outline-2 outline-offset-2 outline-gold',
                        )}
                      />
                    )
                  })}
                </div>
              </div>

              <div className="flex flex-col gap-1.5">
                <span className="text-[13px] font-medium text-text" id="workout-icon-label">
                  Icon
                </span>
                <div
                  role="group"
                  aria-labelledby="workout-icon-label"
                  className="flex flex-wrap gap-2"
                >
                  <button
                    type="button"
                    aria-label="No icon"
                    aria-pressed={iconKey === null}
                    title="No icon"
                    onClick={() => setIconKey(null)}
                    className={cn(
                      'flex size-8 items-center justify-center rounded-thumb transition-colors',
                      iconKey === null
                        ? 'bg-gold text-on-gold'
                        : 'bg-secondary text-text-muted hover:bg-secondary-hover',
                    )}
                  >
                    <X aria-hidden="true" className="size-4" />
                  </button>
                  {WORKOUT_ICON_OPTIONS.map(({ key, label, icon: Icon }) => {
                    const pressed = iconKey === key
                    return (
                      <button
                        key={key}
                        type="button"
                        aria-label={label}
                        aria-pressed={pressed}
                        title={label}
                        onClick={() => setIconKey(pressed ? null : key)}
                        className={cn(
                          'flex size-8 items-center justify-center rounded-thumb transition-colors',
                          pressed
                            ? 'bg-gold text-on-gold'
                            : 'bg-secondary text-text-muted hover:bg-secondary-hover',
                        )}
                      >
                        <Icon aria-hidden="true" className="size-4" />
                      </button>
                    )
                  })}
                </div>
              </div>
            </div>

            <div className="flex min-w-0 flex-col gap-4">
              <ExercisePicker environment={environment} onPick={addExercise} />

              {exercises.length > 0 && (
                <div className="flex flex-col gap-2">
                  {exercises.map((exercise, index) => (
                    <div
                      key={`${exercise.exercise_id}-${index}`}
                      className="rounded-chat border border-edge px-3 py-2"
                    >
                      <div className="mb-1.5 flex items-center justify-between gap-2">
                        <p className="min-w-0 truncate text-sm font-semibold text-text">
                          {exercise.name}
                        </p>
                        <div className="flex shrink-0 items-center gap-1">
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon-sm"
                            aria-label={`Move ${exercise.name} up`}
                            disabled={index === 0}
                            onClick={() => moveExercise(index, -1)}
                          >
                            <ArrowUp />
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon-sm"
                            aria-label={`Move ${exercise.name} down`}
                            disabled={index === exercises.length - 1}
                            onClick={() => moveExercise(index, 1)}
                          >
                            <ArrowDown />
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon-sm"
                            aria-label={`Remove ${exercise.name}`}
                            onClick={() =>
                              setExercises((previous) =>
                                previous.filter((_, position) => position !== index),
                              )
                            }
                          >
                            <X />
                          </Button>
                        </div>
                      </div>

                      {!timed && (
                        <div className="grid grid-cols-2 gap-2 laptop:grid-cols-4">
                          <label className="field-label">
                            Measure
                            <Select
                              value={exercise.mode}
                              onChange={(event) =>
                                updateExercise(index, {
                                  mode: event.target.value as ExerciseMode,
                                })
                              }
                            >
                              <option value="reps">Reps</option>
                              <option value="time">Time</option>
                            </Select>
                          </label>
                          <label className="field-label">
                            Sets
                            <Input
                              type="number"
                              min={1}
                              max={20}
                              value={exercise.sets}
                              onChange={(event) =>
                                updateExercise(index, { sets: event.target.value })
                              }
                            />
                          </label>
                          {exercise.mode === 'reps' ? (
                            <label className="field-label">
                              Reps
                              <Input
                                type="number"
                                min={1}
                                max={1000}
                                value={exercise.reps}
                                onChange={(event) =>
                                  updateExercise(index, { reps: event.target.value })
                                }
                              />
                            </label>
                          ) : (
                            <label className="field-label">
                              Seconds
                              <Input
                                type="number"
                                min={1}
                                max={86400}
                                value={exercise.duration_sec}
                                onChange={(event) =>
                                  updateExercise(index, { duration_sec: event.target.value })
                                }
                              />
                            </label>
                          )}
                          <label className="field-label">
                            Weight (kg, optional)
                            <Input
                              type="number"
                              min={0}
                              max={500}
                              step="any"
                              value={exercise.weight_kg}
                              onChange={(event) =>
                                updateExercise(index, { weight_kg: event.target.value })
                              }
                            />
                          </label>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {saveError && (
            <InlineError>
              Could not save the workout ({saveError.message}). Check the details and try again.
            </InlineError>
          )}

          <div className="flex gap-2">
            <Button type="submit" variant="primary" disabled={incomplete} className="flex-1">
              {template ? 'Save workout' : 'Add workout'}
            </Button>
            <Button type="button" variant="secondary" onClick={onClose}>
              Cancel
            </Button>
          </div>
        </fieldset>
      </form>
    </div>
  )
}
