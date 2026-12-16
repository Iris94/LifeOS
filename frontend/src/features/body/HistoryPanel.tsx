import { useMemo, useState } from 'react'
import { createDataTableColumnHelper, DataTable } from '@/components/data/DataTable'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Textarea } from '@/components/ui/textarea'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import {
  useAnalyzeFoodMutation,
  useDeleteFoodMutation,
  useFoodEntriesQuery,
  useUpdateFoodMutation,
  useWorkoutLogsQuery,
} from './api'
import { useFollowFoodAnalysis } from './useFoodAnalysis'
import { WorkoutLogger } from './WorkoutLogger'
import { ENVIRONMENT_LABELS, type FoodEntry, type WorkoutLog } from './schemas'

const PAGE_SIZE = 20

function displayDate(isoDate: string): string {
  const [year, month, day] = isoDate.split('-').map(Number)
  return new Date(year, month - 1, day).toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}

function summarize(log: WorkoutLog): string {
  const skipped =
    !log.is_timed &&
    log.exercises.every((exercise) =>
      exercise.sets.every((set) => (set.reps ?? set.duration_sec ?? 0) === 0),
    )
  if (skipped) return 'Skipped'

  const count = log.exercises.length
  const label = `${count} ${count === 1 ? 'exercise' : 'exercises'}`
  if (log.is_timed) return label

  let reps = 0
  let seconds = 0
  for (const exercise of log.exercises) {
    for (const set of exercise.sets) {
      reps += set.reps ?? 0
      seconds += set.duration_sec ?? 0
    }
  }
  const parts = [label]
  if (reps > 0) parts.push(`${reps} reps`)
  if (seconds > 0) parts.push(`${seconds}s`)
  return parts.join(', ')
}

function foodStatusLabel(entry: FoodEntry): string {
  switch (entry.analysis_status) {
    case 'done':
      return 'Done'
    case 'pending':
      return 'Analyzing…'
    case 'failed':
      return entry.analysis_error ? `Failed: ${entry.analysis_error}` : 'Failed'
    default:
      return 'Not analyzed'
  }
}

const workoutHelper = createDataTableColumnHelper<WorkoutLog>()
const workoutColumns = [
  workoutHelper.accessor((row) => row.performed_on, {
    id: 'date',
    header: 'Date',
    sortFn: 'alphanumeric',
    cell: (info) => displayDate(info.getValue<string>()),
    meta: { mobile: 'value' },
  }),
  workoutHelper.accessor('workout_name', {
    header: 'Workout',
    sortFn: 'alphanumeric',
    meta: { mobile: 'title' },
  }),
  workoutHelper.accessor((row) => ENVIRONMENT_LABELS[row.environment], {
    id: 'environment',
    header: 'Environment',
    sortFn: 'alphanumeric',
    cell: (info) => info.getValue<string>(),
    meta: { mobile: 'subtitle' },
  }),
  workoutHelper.accessor((row) => summarize(row), {
    id: 'summary',
    header: 'Summary',
    sortFn: 'alphanumeric',
    cell: (info) => info.getValue<string>(),
    meta: { mobile: 'meta' },
  }),
  workoutHelper.accessor((row) => row.duration_sec ?? undefined, {
    id: 'duration',
    header: 'Duration',
    sortFn: 'basic',
    cell: (info) => {
      const value = info.getValue<number | undefined>()
      return value === undefined ? '—' : `${Math.round(value / 60)} min`
    },
    meta: { mobile: 'meta', align: 'right' },
  }),
  workoutHelper.accessor((row) => row.notes ?? '', {
    id: 'notes',
    header: 'Notes',
    cell: (info) => info.getValue<string>() || '—',
    meta: { mobile: 'meta' },
  }),
]

const foodHelper = createDataTableColumnHelper<FoodEntry>()
const foodColumns = [
  foodHelper.accessor((row) => `${row.eaten_from} ${row.eaten_to}`, {
    id: 'period',
    header: 'Period',
    sortFn: 'alphanumeric',
    cell: (info) => {
      const row = info.row.original
      return row.eaten_from === row.eaten_to
        ? displayDate(row.eaten_from)
        : `${displayDate(row.eaten_from)} – ${displayDate(row.eaten_to)}`
    },
    meta: { mobile: 'title' },
  }),
  foodHelper.accessor('raw_text', {
    header: 'Text',
    cell: (info) => (
      <span className="block max-w-72 truncate">{info.getValue<string>()}</span>
    ),
    meta: { mobile: 'subtitle' },
  }),
  foodHelper.accessor((row) => row.analysis?.summary ?? '', {
    id: 'analysis',
    header: 'Analysis',
    sortFn: 'alphanumeric',
    cell: (info) => info.getValue<string>() || '—',
    meta: { mobile: 'meta' },
  }),
  foodHelper.accessor((row) => row.analysis_status, {
    id: 'status',
    header: 'Status',
    sortFn: 'alphanumeric',
    cell: (info) => foodStatusLabel(info.row.original),
    meta: { mobile: 'meta', align: 'right' },
  }),
]

function Pager({
  page,
  pageCount,
  total,
  noun,
  disabled,
  onPage,
}: {
  page: number
  pageCount: number
  total: number
  /** Singular and plural. */
  noun: [string, string]
  disabled: boolean
  onPage: (page: number) => void
}) {
  return (
    <div className="mt-3 flex items-center justify-between">
      <Button
        type="button"
        variant="secondary"
        size="sm"
        disabled={page === 0 || disabled}
        onClick={() => onPage(page - 1)}
      >
        Previous
      </Button>
      <span className="text-xs text-(--text-muted)" aria-live="polite">
        Page {page + 1} of {pageCount} • {total} {total === 1 ? noun[0] : noun[1]}
      </span>
      <Button
        type="button"
        variant="secondary"
        size="sm"
        disabled={page >= pageCount - 1 || disabled}
        onClick={() => onPage(page + 1)}
      >
        Next
      </Button>
    </div>
  )
}

function FoodEntryModal({ entry, onClose }: { entry: FoodEntry; onClose: () => void }) {
  const updateMutation = useUpdateFoodMutation()
  const deleteMutation = useDeleteFoodMutation()
  const analyzeMutation = useAnalyzeFoodMutation()
  const followAnalysis = useFollowFoodAnalysis()
  const [draft, setDraft] = useState(entry.raw_text)
  const busy =
    updateMutation.isPending || deleteMutation.isPending || analyzeMutation.isPending
  const changed = draft.trim() !== entry.raw_text

  const save = async () => {
    if (busy || draft.trim() === '') return
    try {
      const saved = await updateMutation.mutateAsync({
        id: entry.id,
        body: { raw_text: draft.trim() },
      })
      followAnalysis(saved)
      onClose()
    } catch {
      // saveError renders below; the draft stays.
    }
  }

  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      title="Food entry"
      description={`${displayDate(entry.eaten_from)} – ${displayDate(entry.eaten_to)}`}
      dirty={changed}
      busyLabel={busy ? 'Saving food entry' : undefined}
      footer={
        <div className="flex w-full items-center justify-between gap-3">
          <ConfirmButton
            variant="ghost"
            className="text-(--gold-text)"
            confirmLabel="Delete this food entry?"
            disabled={busy}
            onConfirm={() => {
              void deleteMutation.mutateAsync(entry.id).then(onClose, () => {})
            }}
          >
            Delete
          </ConfirmButton>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="secondary"
              disabled={entry.analysis_status === 'pending' || busy}
              onClick={() => {
                void analyzeMutation
                  .mutateAsync(entry.id)
                  .then((started) => {
                    followAnalysis(started)
                    onClose()
                  }, () => {})
              }}
            >
              Analyze again
            </Button>
            <Button
              type="button"
              variant="primary"
              disabled={!changed || draft.trim() === '' || busy}
              onClick={() => void save()}
            >
              Save
            </Button>
          </div>
        </div>
      }
    >
      <div className="flex flex-col gap-4">
        <label className="field-label">
          Text
          <Textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            maxLength={4000}
            className="min-h-32"
          />
        </label>

        <p className="text-xs text-(--text-muted)">
          Status: {foodStatusLabel(entry)}
        </p>

        {entry.analysis_status === 'failed' && (
          <p role="alert" className="text-sm break-words text-(--gold-text)">
            Analysis failed{entry.analysis_error ? `: ${entry.analysis_error}` : ''}.
          </p>
        )}

        {entry.analysis && (
          <div className="flex flex-col gap-2">
            <p className="text-sm text-(--text)">{entry.analysis.summary}</p>
            <p className="text-sm text-(--text-muted)">
              ~{entry.analysis.estimate.kcal_min}–{entry.analysis.estimate.kcal_max} kcal •{' '}
              {entry.analysis.estimate.protein_g}g protein • {entry.analysis.estimate.carbs_g}g
              carbs • {entry.analysis.estimate.fat_g}g fat
            </p>
            {entry.analysis.observations.length > 0 && (
              <ul className="list-disc pl-5 text-sm text-(--text-muted)">
                {entry.analysis.observations.map((observation, index) => (
                  <li key={index}>{observation}</li>
                ))}
              </ul>
            )}
            <p className="text-xs text-(--text-muted)">Estimate only.</p>
          </div>
        )}

        {entry.neuro_comment && (
          <p className="text-sm text-(--text)">
            <span className="section-label mr-2">Neuro</span>
            {entry.neuro_comment}
          </p>
        )}

        {updateMutation.isError && (
          <p role="alert" className="text-sm text-(--gold-text)">
            Could not save the entry ({updateMutation.error.message}).
          </p>
        )}
        {deleteMutation.isError && (
          <p role="alert" className="text-sm text-(--gold-text)">
            Could not delete the entry ({deleteMutation.error.message}).
          </p>
        )}
        {analyzeMutation.isError && (
          <p role="alert" className="text-sm text-(--gold-text)">
            Could not start the analysis ({analyzeMutation.error.message}).
          </p>
        )}
      </div>
    </Modal>
  )
}

type HistoryTab = 'workouts' | 'food'

/**
 * Everything logged, newest first, 20 per server page: workouts open their
 * log form for editing on a row click; a food row opens the entry modal.
 */
export function HistoryPanel() {
  const [tab, setTab] = useState<HistoryTab>('workouts')
  const [workoutPage, setWorkoutPage] = useState(0)
  const [foodPage, setFoodPage] = useState(0)
  const [editingLog, setEditingLog] = useState<WorkoutLog | null>(null)
  const [editingFoodId, setEditingFoodId] = useState<string | null>(null)
  const [loggerDirty, setLoggerDirty] = useState(false)
  const [loggerPending, setLoggerPending] = useState(false)
  const [loggerValid, setLoggerValid] = useState(false)

  const logsQuery = useWorkoutLogsQuery(PAGE_SIZE, workoutPage * PAGE_SIZE)
  const foodQuery = useFoodEntriesQuery(PAGE_SIZE, foodPage * PAGE_SIZE)
  const logRows = useMemo(() => logsQuery.data?.items ?? [], [logsQuery.data])
  const foodRows = useMemo(() => foodQuery.data?.items ?? [], [foodQuery.data])
  const editingFood =
    editingFoodId !== null
      ? (foodRows.find((row) => row.id === editingFoodId) ?? null)
      : null
  const logTotal = logsQuery.data?.total ?? 0
  const foodTotal = foodQuery.data?.total ?? 0
  const logPageCount = Math.max(1, Math.ceil(logTotal / PAGE_SIZE))
  const foodPageCount = Math.max(1, Math.ceil(foodTotal / PAGE_SIZE))

  // Deleting the last row of the last page leaves that page empty.
  if (logsQuery.data && workoutPage >= logPageCount) setWorkoutPage(logPageCount - 1)
  if (foodQuery.data && foodPage >= foodPageCount) setFoodPage(foodPageCount - 1)

  const openLog = (log: WorkoutLog) => {
    setLoggerDirty(false)
    setLoggerPending(false)
    setLoggerValid(false)
    setEditingLog(log)
  }

  return (
    <div>
      <div role="tablist" aria-label="History" className="mb-4 flex gap-1">
        {(
          [
            { value: 'workouts', label: 'Workouts' },
            { value: 'food', label: 'Food' },
          ] as { value: HistoryTab; label: string }[]
        ).map((option) => (
          <Button
            key={option.value}
            type="button"
            role="tab"
            aria-selected={tab === option.value}
            size="chip"
            variant={tab === option.value ? 'primary' : 'ghost'}
            onClick={() => setTab(option.value)}
          >
            {option.label}
          </Button>
        ))}
      </div>

      {tab === 'workouts' ? (
        <>
          <DataTable
            columns={workoutColumns}
            data={logRows}
            loading={logsQuery.isPending}
            error={
              logsQuery.isError
                ? `Could not load workout history (${logsQuery.error.message}).`
                : null
            }
            emptyText="No workouts logged yet. Log one from its card above."
            onRowClick={openLog}
            // The server pages the rows; sorting one page would mislead.
            enableSorting={logPageCount === 1}
            getRowId={(row) => row.id}
          />
          <Pager
            page={workoutPage}
            pageCount={logPageCount}
            total={logTotal}
            noun={['workout', 'workouts']}
            disabled={logsQuery.isPending}
            onPage={setWorkoutPage}
          />
        </>
      ) : (
        <>
          <DataTable
            columns={foodColumns}
            data={foodRows}
            loading={foodQuery.isPending}
            error={
              foodQuery.isError
                ? `Could not load food history (${foodQuery.error.message}).`
                : null
            }
            emptyText="No food entries yet. Write what you ate in the Food panel."
            onRowClick={(row) => setEditingFoodId(row.id)}
            enableSorting={foodPageCount === 1}
            getRowId={(row) => row.id}
          />
          <Pager
            page={foodPage}
            pageCount={foodPageCount}
            total={foodTotal}
            noun={['entry', 'entries']}
            disabled={foodQuery.isPending}
            onPage={setFoodPage}
          />
        </>
      )}

      <Modal
        open={editingLog !== null}
        onOpenChange={(open) => {
          if (!open) setEditingLog(null)
        }}
        title="Edit workout log"
        dirty={loggerDirty}
        busyLabel={loggerPending ? 'Saving workout log' : undefined}
        footer={
          <div className="flex w-full justify-end">
            <Button
              type="submit"
              form="workout-logger-form"
              variant="primary"
              disabled={!loggerValid || loggerPending}
            >
              Save changes
            </Button>
          </div>
        }
      >
        {editingLog && (
          <WorkoutLogger
            key={editingLog.id}
            log={editingLog}
            onClose={() => setEditingLog(null)}
            onDirtyChange={setLoggerDirty}
            onPendingChange={setLoggerPending}
            onValidityChange={setLoggerValid}
          />
        )}
      </Modal>

      {editingFood && (
        <FoodEntryModal
          key={`${editingFood.id}-${editingFood.updated_at}`}
          entry={editingFood}
          onClose={() => setEditingFoodId(null)}
        />
      )}
    </div>
  )
}
