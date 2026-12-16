import { lazy, Suspense, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { formatDayMonth } from '@/lib/format'
import { useProgressQuery } from './api'
import { ExercisePicker } from './ExercisePicker'
import type { ExerciseSearchItem, ProgressMetric } from './schemas'

const ProgressChart = lazy(() => import('./ProgressChart'))

const METRIC_OPTIONS: { value: ProgressMetric; label: string }[] = [
  { value: 'workouts', label: 'Workouts per week' },
  { value: 'minutes', label: 'Active minutes per week' },
  { value: 'reps', label: 'Total reps per week' },
  { value: 'best_set', label: 'Best set' },
]

const PERIODS = [8, 12, 26] as const

function formatValue(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(1)
}

/**
 * Weekly progress from the logged workouts (the numbers always come from
 * the backend). Measure and period pickers, a last-4-vs-previous-4
 * comparison, the chart, and the body agent's focus sentence when it
 * wrote one. The same points are listed for screen readers.
 */
export function ProgressPanel() {
  const [metric, setMetric] = useState<ProgressMetric>('workouts')
  const [weeks, setWeeks] = useState<number>(12)
  const [exerciseId, setExerciseId] = useState('')
  const [chosenExercise, setChosenExercise] = useState<ExerciseSearchItem | null>(null)

  const progressQuery = useProgressQuery(
    metric,
    weeks,
    metric === 'best_set' ? exerciseId : undefined,
  )
  const data = progressQuery.data
  const noData =
    data !== undefined &&
    data.points.every((point) => point.value === null || point.value === 0)

  const pickExercise = (exercise: ExerciseSearchItem) => {
    setExerciseId(exercise.id)
    setChosenExercise(exercise)
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end gap-3">
        <label className="field-label min-w-52 flex-1">
          Measure
          <select
            value={metric}
            onChange={(event) => setMetric(event.target.value as ProgressMetric)}
            className="field"
          >
            {METRIC_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <div className="flex flex-col gap-1.5">
          <span className="text-[13px] font-medium text-(--text)" id="progress-period-label">
            Period
          </span>
          <div
            role="group"
            aria-labelledby="progress-period-label"
            className="flex gap-1 rounded-full bg-(image:--surface-pop) px-2 py-1 shadow-[var(--highlight),var(--shadow-card)]"
          >
            {PERIODS.map((period) => (
              <Button
                key={period}
                type="button"
                size="chip"
                variant={weeks === period ? 'primary' : 'ghost'}
                aria-pressed={weeks === period}
                onClick={() => setWeeks(period)}
              >
                {period}w
              </Button>
            ))}
          </div>
        </div>
      </div>

      {metric === 'best_set' &&
        (chosenExercise ? (
          <p className="flex items-center gap-3 text-sm text-(--text)">
            <span>
              Exercise: <span className="font-semibold">{chosenExercise.name}</span>
            </span>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => {
                setChosenExercise(null)
                setExerciseId('')
              }}
            >
              Change
            </Button>
          </p>
        ) : (
          <ExercisePicker environment="gym" onPick={pickExercise} />
        ))}

      {metric === 'best_set' && !exerciseId ? (
        <p className="text-sm text-(--text-muted)">Choose an exercise to see its best sets.</p>
      ) : progressQuery.isPending ? (
        <Skeleton className="h-64 w-full bg-(--secondary)" aria-busy="true" />
      ) : progressQuery.isError ? (
        <p role="alert" className="text-sm text-(--gold-text)">
          Could not load progress ({progressQuery.error.message}).
        </p>
      ) : (
        data && (
          <>
            <div className="flex flex-wrap gap-x-8 gap-y-2">
              <p className="text-sm text-(--text)">
                <span className="section-label block">Last 4 weeks</span>
                {formatValue(data.comparison.current)}{' '}
                <span className="text-(--text-muted)">{data.unit}</span>
              </p>
              <p className="text-sm text-(--text)">
                <span className="section-label block">Previous 4 weeks</span>
                {formatValue(data.comparison.previous)}{' '}
                <span className="text-(--text-muted)">{data.unit}</span>
              </p>
              <p className="text-sm text-(--text)">
                <span className="section-label block">Change</span>
                {data.comparison.change_pct === null
                  ? '—'
                  : `${data.comparison.change_pct > 0 ? '+' : ''}${formatValue(data.comparison.change_pct)}%`}
              </p>
            </div>

            <Suspense fallback={<Skeleton className="h-64 w-full bg-(--secondary)" />}>
              <ProgressChart points={data.points} unit={data.unit} />
            </Suspense>

            <ul className="sr-only">
              {data.points.map((point) => (
                <li key={point.week_start}>
                  Week of {formatDayMonth(point.week_start)}:{' '}
                  {point.value === null ? 'no data' : `${formatValue(point.value)} ${data.unit}`}
                </li>
              ))}
            </ul>

            {noData && (
              <p className="text-sm text-(--text-muted)">
                Log your first workout to see progress.
              </p>
            )}
            {metric === 'minutes' && data.missing_duration > 0 && (
              <p className="text-xs text-(--text-muted)">
                {data.missing_duration}{' '}
                {data.missing_duration === 1 ? 'workout has' : 'workouts have'} no duration
                and {data.missing_duration === 1 ? 'is' : 'are'} not counted.
              </p>
            )}
            {data.focus && (
              <p className="text-sm text-(--text)">
                {data.focus.note}{' '}
                <span className="text-(--text-muted)">— {data.focus.agent}</span>
              </p>
            )}
          </>
        )
      )}
    </div>
  )
}
