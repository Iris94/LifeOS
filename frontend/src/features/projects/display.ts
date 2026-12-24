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

/** Changes when a version arrives or is decided. */
export function documentsKey(project: Project): string {
  return `${project.latest_version}-${project.waiting_document_id}`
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

/** One message that sets a coding agent to work inside the repository. It
 * names no version, so it is always the newest one. */
export const AGENT_TASK = `Pull the newest changes, then open the highest-numbered file in
\`docs/lifeos/\`. That is the current plan. Read all of it, follow its "How to
work with this file" section and do its work items in order.

When you stop, fill in the whole \`## Response\` section of that same file. Write
as much as you can, because the next plan is written from it alone:

- for every work item: status, what you did, files and functions changed, what
  differs from the plan and why, how you checked it with the real result, and
  what is left;
- an answer to every question the plan asks;
- extra work, decisions, problems, risks and debt you found, what you tried
  and gave up, and what the plan got wrong;
- every question you have for the next version and what you would do next.

If the file has no such lines in its Response, add them. Do not shorten and do
not claim a check you did not run. Never write passwords, keys or personal data.
Change nothing else in that file and create no new version. Commit the Response
with the work and push.
`

/** Goes into the AGENTS.md of the user's own repository. */
export const AGENTS_SNIPPET = `## Architecture plan

The current plan is the highest-numbered file in \`docs/lifeos/\`. Read it
before starting and follow its "How to work with this file" section. When
you finish, fill in its whole \`## Response\` section in detail: every work
item, what changed and why, how it was checked, the answers to its
questions, and your own questions for the next version. Commit it with the
work and push. Never edit the rest of the file and never create new
versions; Life OS writes those.
`
