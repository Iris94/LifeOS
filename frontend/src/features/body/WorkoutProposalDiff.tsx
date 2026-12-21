import { cn } from '@/lib/utils'
import {
  templatePayloadSchema,
  type AgentProposal,
  type PlannedExercise,
} from '@/features/briefing/schemas'

/**
 * Body-domain renderer for workout proposals: the reusable compare view
 * behind the briefing proposal modal. For an update it places the base
 * snapshot and the proposed template side by side (changed rows marked);
 * for a create it shows the proposed program as a filled form summary.
 * Other domains register their own renderer by proposal kind.
 */

function exerciseDetail(exercise: PlannedExercise): string {
  const parts: string[] = []
  if (exercise.sets !== null && exercise.reps !== null)
    parts.push(`${exercise.sets} × ${exercise.reps}`)
  else if (exercise.sets !== null && exercise.duration_sec !== null)
    parts.push(`${exercise.sets} × ${exercise.duration_sec}s`)
  if (exercise.weight_kg !== null) parts.push(`${exercise.weight_kg} kg`)
  return parts.length > 0 ? parts.join(', ') : '—'
}

function humanName(id: string): string {
  return id.replaceAll('_', ' ')
}

function displayValue(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'boolean') return value ? 'yes' : 'no'
  return String(value)
}

function resolveName(exercise: PlannedExercise, other?: PlannedExercise): string {
  return exercise.name ?? other?.name ?? humanName(exercise.exercise_id)
}

function metaLine(template: ReturnType<typeof templatePayloadSchema.parse>): string {
  const parts = [template.environment]
  if (template.is_timed) parts.push('timed')
  if (template.duration_sec !== null) parts.push(`${Math.round(template.duration_sec / 60)} min`)
  if (template.color_key) parts.push(template.color_key)
  if (template.icon_key) parts.push(template.icon_key)
  return parts.join(' · ')
}

export function WorkoutProposalDiff({ proposal }: { proposal: AgentProposal }) {
  const parsed = templatePayloadSchema.safeParse(proposal.payload)
  if (!parsed.success) {
    return <p className="text-text-muted text-sm">This proposal payload could not be read.</p>
  }
  const next = parsed.data

  if (proposal.kind === 'workout_create') {
    return (
      <div className="flex flex-col gap-3">
        <p className="text-text-muted text-sm">{metaLine(next)}</p>
        <ul className="flex flex-col gap-1">
          {next.exercises.map((exercise, index) => (
            <li
              key={index}
              className="rounded-chip bg-secondary text-text flex items-center justify-between gap-3 px-3 py-2 text-sm"
            >
              <span>{resolveName(exercise)}</span>
              <span className="font-mono text-xs">{exerciseDetail(exercise)}</span>
            </li>
          ))}
        </ul>
      </div>
    )
  }

  const baseParsed = templatePayloadSchema.safeParse(proposal.base_snapshot)
  const base = baseParsed.success ? baseParsed.data : null
  if (!base) {
    return (
      <ul className="flex flex-col gap-1">
        {next.exercises.map((exercise, index) => (
          <li key={index} className="text-text text-sm">
            {resolveName(exercise)} — {exerciseDetail(exercise)}
          </li>
        ))}
      </ul>
    )
  }

  const scalarFields = [
    'name',
    'environment',
    'color_key',
    'icon_key',
    'is_timed',
    'duration_sec',
  ] as const
  const scalarDiffs = scalarFields
    .filter((field) => base[field] !== next[field])
    .map((field) => `${field}: ${displayValue(base[field])} → ${displayValue(next[field])}`)
  const max = Math.max(base.exercises.length, next.exercises.length)

  return (
    <div className="flex flex-col gap-3">
      {scalarDiffs.length > 0 && (
        <ul className="text-text flex flex-col gap-1 text-sm">
          {scalarDiffs.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}
      <div className="grid gap-3 laptop:grid-cols-2">
        <div className="rounded-chat border-edge border p-3">
          <p className="section-label mb-2">Current</p>
          <p className="text-text-muted mb-2 text-xs">{metaLine(base)}</p>
          <ul className="flex flex-col gap-1">
            {Array.from({ length: max }, (_, index) => base.exercises[index]).map(
              (exercise, index) => {
                if (!exercise) return null
                const counterpart = next.exercises[index]
                const changed =
                  !counterpart ||
                  exercise.exercise_id !== counterpart.exercise_id ||
                  exerciseDetail(exercise) !== exerciseDetail(counterpart)
                return (
                  <li
                    key={index}
                    className={cn(
                      'rounded-chip text-text flex items-center justify-between gap-3 px-2 py-1.5 text-sm',
                      changed ? 'bg-secondary' : 'text-text-muted',
                    )}
                  >
                    <span className="min-w-0 truncate">{resolveName(exercise, counterpart)}</span>
                    <span className="shrink-0 font-mono text-xs">{exerciseDetail(exercise)}</span>
                  </li>
                )
              },
            )}
          </ul>
        </div>
        <div className="rounded-chat border-edge border p-3">
          <p className="section-label mb-2">Proposed</p>
          <p className="text-text-muted mb-2 text-xs">{metaLine(next)}</p>
          <ul className="flex flex-col gap-1">
            {Array.from({ length: max }, (_, index) => next.exercises[index]).map(
              (exercise, index) => {
                if (!exercise) return null
                const counterpart = base.exercises[index]
                const changed =
                  !counterpart ||
                  exercise.exercise_id !== counterpart.exercise_id ||
                  exerciseDetail(exercise) !== exerciseDetail(counterpart)
                return (
                  <li
                    key={index}
                    className={cn(
                      'rounded-chip text-text flex items-center justify-between gap-3 px-2 py-1.5 text-sm',
                      changed && 'bg-secondary-hover font-semibold',
                    )}
                  >
                    <span className="min-w-0 truncate">{resolveName(exercise, counterpart)}</span>
                    <span className="shrink-0 font-mono text-xs">{exerciseDetail(exercise)}</span>
                  </li>
                )
              },
            )}
          </ul>
        </div>
      </div>
    </div>
  )
}
