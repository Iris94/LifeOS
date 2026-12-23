import { useState } from 'react'
import { Lock } from 'lucide-react'
import { Link } from 'react-router'

import { CoreLoader } from '@/components/feedback/CoreLoader'
import { InlineError } from '@/components/feedback/InlineError'
import { Input } from '@/components/ui/input'
import { formatDayMonth } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useProjectsQuery, useRepositoriesQuery } from './api'
import type { Repository } from './schemas'

const SEARCH_FROM = 9

function shortName(fullName: string): string {
  return fullName.split('/').at(-1) ?? fullName
}

function facts(repository: Repository): string {
  return [
    repository.language,
    repository.pushed_at && `Pushed ${formatDayMonth(repository.pushed_at.slice(0, 10))}`,
  ]
    .filter(Boolean)
    .join(' • ')
}

function Tile({
  chosen,
  label,
  onPick,
  repository,
  unavailableBy,
}: {
  chosen: boolean
  label: string
  onPick: () => void
  repository?: Repository
  /** Title of the project that already holds this repository, if any. */
  unavailableBy?: string
}) {
  const unavailable = Boolean(unavailableBy)
  return (
    <button
      type="button"
      disabled={unavailable}
      aria-label={unavailable ? `${label} (used by ${unavailableBy})` : label}
      aria-pressed={chosen}
      onClick={onPick}
      className={cn(
        'rounded-thumb flex min-h-28 min-w-0 flex-col p-3 text-left transition-colors',
        chosen ? 'bg-selected text-on-selected' : 'bg-secondary text-text hover:bg-secondary-hover',
        unavailable && 'opacity-40 disabled:cursor-not-allowed',
      )}
    >
      <span className="flex w-full items-center gap-2 text-sm font-semibold">
        <span className="min-w-0 flex-1 truncate">
          {repository ? shortName(repository.full_name) : 'No repository'}
        </span>
        {repository?.private && <Lock aria-label="Private" className="size-3.5 shrink-0" />}
      </span>
      <span className={cn('mt-1 line-clamp-2 text-xs', !chosen && 'text-text-muted')}>
        {repository ? repository.description || 'No description' : 'Only an idea for now'}
      </span>
      {repository && (
        <span
          className={cn(
            'mt-auto truncate pt-2 font-mono text-[0.7rem]',
            !chosen && 'text-text-muted',
          )}
        >
          {unavailable ? `Used by ${unavailableBy}` : facts(repository)}
        </span>
      )}
    </button>
  )
}

/** Every repository as a tile, always visible; exactly one can be chosen. */
export function RepositoryPicker({
  value,
  onChange,
  currentProjectId,
}: {
  value: string
  onChange: (fullName: string) => void
  /** The project being edited: its own repository stays selectable. */
  currentProjectId?: string
}) {
  const query = useRepositoriesQuery()
  const projects = useProjectsQuery()
  const [search, setSearch] = useState('')
  const all = query.data ?? []
  const shown = all.filter((row) =>
    `${row.full_name} ${row.description}`.toLowerCase().includes(search.trim().toLowerCase()),
  )
  // A repository another project already holds cannot be picked here.
  const takenBy = new Map<string, string>()
  for (const project of projects.data ?? []) {
    if (
      project.repo_full_name &&
      project.id !== currentProjectId &&
      !takenBy.has(project.repo_full_name)
    ) {
      takenBy.set(project.repo_full_name, project.title)
    }
  }

  return (
    <div className="field-label">
      <span>GitHub repository (optional)</span>
      {query.isPending ? (
        <CoreLoader variant="inline" size={44} label="Asking GitHub for your repositories" />
      ) : query.isError ? (
        <>
          <InlineError>{query.error.message}</InlineError>
          <Link to="/settings" className="text-gold-text text-xs underline underline-offset-4">
            Open Settings
          </Link>
          {value && <Tile chosen={false} label="No repository" onPick={() => onChange('')} />}
        </>
      ) : (
        <>
          {all.length > SEARCH_FROM && (
            <Input
              aria-label="Search repositories"
              placeholder="Search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              // Enter would save the whole form.
              onKeyDown={(event) => event.key === 'Enter' && event.preventDefault()}
            />
          )}
          <div className="laptop:grid-cols-3 grid max-h-96 grid-cols-1 gap-2 overflow-y-auto">
            {!search && <Tile chosen={!value} label="No repository" onPick={() => onChange('')} />}
            {shown.map((row) => (
              <Tile
                key={row.full_name}
                chosen={row.full_name === value}
                label={row.full_name}
                repository={row}
                unavailableBy={row.full_name === value ? undefined : takenBy.get(row.full_name)}
                onPick={() => onChange(row.full_name)}
              />
            ))}
          </div>
          {shown.length === 0 && (
            <p className="text-text-muted text-xs font-normal">
              {all.length ? 'Nothing matches.' : 'The token does not see any repository.'}
            </p>
          )}
        </>
      )}
    </div>
  )
}
