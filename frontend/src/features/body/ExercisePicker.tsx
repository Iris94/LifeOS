import { useEffect, useState } from 'react'
import { Dumbbell } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { useExercisesQuery } from './api'
import type { ExerciseSearchItem, WorkoutEnvironment } from './schemas'
import { InlineError } from '@/components/feedback/InlineError'

interface ExercisePickerProps {
  environment: WorkoutEnvironment
  onPick: (exercise: ExerciseSearchItem) => void
}

function ExerciseResult({
  exercise,
  onPick,
}: {
  exercise: ExerciseSearchItem
  onPick: (exercise: ExerciseSearchItem) => void
}) {
  const [imageFailed, setImageFailed] = useState(false)
  const showImage = exercise.image_url !== null && !imageFailed

  return (
    <button
      type="button"
      onClick={() => onPick(exercise)}
      className="flex w-full items-center gap-3 rounded-chat px-2 py-1 text-left transition-colors hover:bg-secondary-hover"
    >
      {showImage ? (
        <img
          src={exercise.image_url ?? undefined}
          alt=""
          loading="lazy"
          onError={() => setImageFailed(true)}
          className="size-11 shrink-0 rounded-thumb bg-secondary object-cover"
        />
      ) : (
        <span className="flex size-11 shrink-0 items-center justify-center rounded-thumb bg-secondary text-text-muted">
          <Dumbbell aria-hidden="true" className="size-5" />
        </span>
      )}
      <span className="min-w-0">
        <span className="block truncate text-sm font-medium text-text">{exercise.name}</span>
        <span className="block text-xs text-text-muted">{exercise.muscle}</span>
      </span>
    </button>
  )
}

/**
 * Search box for the workout editor: text search (debounced 250 ms) and a
 * muscle filter, starting from the exercises of the workout's environment.
 * Picking a result hands the exercise to the editor's list.
 */
export function ExercisePicker({ environment, onPick }: ExercisePickerProps) {
  const [query, setQuery] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [muscle, setMuscle] = useState('')

  const [previousEnvironment, setPreviousEnvironment] = useState(environment)
  if (environment !== previousEnvironment) {
    setPreviousEnvironment(environment)
    setMuscle('')
  }

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedQuery(query), 250)
    return () => window.clearTimeout(timer)
  }, [query])

  const exercisesQuery = useExercisesQuery({
    environment,
    query: debouncedQuery,
    muscle,
    limit: 20,
  })

  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-1 gap-2 laptop:grid-cols-[1fr_12rem]">
        <label className="field-label">
          Search exercises
          <Input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Push-up, squat, row…"
            type="search"
            autoComplete="off"
          />
        </label>
        <label className="field-label">
          Muscle
          <Select
            value={muscle}
            onChange={(event) => setMuscle(event.target.value)}
          >
            <option value="">All muscles</option>
            {(exercisesQuery.data?.muscles ?? []).map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </Select>
        </label>
      </div>

      {exercisesQuery.isPending ? (
        <div className="flex flex-col gap-1" aria-busy="true">
          {[0, 1, 2].map((index) => (
            <Skeleton key={index} className="h-[52px] w-full bg-secondary" />
          ))}
        </div>
      ) : exercisesQuery.isError ? (
        <InlineError>
          Could not load exercises ({exercisesQuery.error.message}).
        </InlineError>
      ) : exercisesQuery.data.items.length === 0 ? (
        <p className="text-sm text-text-muted">No exercises found.</p>
      ) : (
        <div className="grid max-h-56 grid-cols-1 gap-1 overflow-y-auto pr-1 laptop:grid-cols-2">
          {exercisesQuery.data.items.map((exercise) => (
            <ExerciseResult key={exercise.id} exercise={exercise} onPick={onPick} />
          ))}
        </div>
      )}
    </div>
  )
}
