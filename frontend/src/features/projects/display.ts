import { formatDayMonth } from '@/lib/format'
import type { Project, ProjectStatus } from './schemas'

export const STATUS_LABELS: Record<ProjectStatus, string> = {
  idea: 'Idea',
  shaping: 'Shaping',
  active: 'Active',
  paused: 'Paused',
  done: 'Done',
}

export const ITEM_LABELS: Record<string, string> = {
  open: 'Open',
  done: 'Done',
  partial: 'Partly done',
  changed: 'Done differently',
  skipped: 'Skipped',
}

/** "Tetris rework" is TR, "Tetris" is TE. */
export function projectInitials(title: string): string {
  const [first = '?', second] = title.match(/[\p{L}\p{N}]+/gu) ?? []
  return (second ? first.charAt(0) + second.charAt(0) : first.slice(0, 2)).toUpperCase()
}

/** v003, like the file name in the repository. */
export function versionLabel(version: number): string {
  return `v${String(version).padStart(3, '0')}`
}

export function moneyLine(project: Project): string {
  const spent = `${project.spent_bam.toLocaleString('en-US')} KM`
  return project.budget_bam === null
    ? `${spent} spent`
    : `${spent} of ${project.budget_bam.toLocaleString('en-US')} KM`
}

/** Deadline, version and money in one line; parts that do not exist are left out. */
export function factsLine(project: Project): string {
  return [
    project.target_date && `Due ${formatDayMonth(project.target_date)}`,
    project.latest_version !== null && versionLabel(project.latest_version),
    (project.budget_bam !== null || project.spent_bam > 0) && moneyLine(project),
  ]
    .filter(Boolean)
    .join(' • ')
}

/** Goes into the AGENTS.md of the user's own repository. */
export const AGENTS_SNIPPET = `## Architecture plan

The current plan is the highest-numbered file in \`docs/lifeos/\`. Read it
before starting. When you finish, fill in only its \`## Response\` section:
one line per work item ID, plus extra work and open questions. Never edit
the rest of the file and never create new versions; Life OS writes those.
`
