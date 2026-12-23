import { useState } from 'react'
import { ChevronDown, Lock } from 'lucide-react'
import { Link } from 'react-router'

import { CoreLoader } from '@/components/feedback/CoreLoader'
import { InlineError } from '@/components/feedback/InlineError'
import { Input } from '@/components/ui/input'
import { formatDayMonth } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useRepositoriesQuery } from './api'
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
}: {
  chosen: boolean
  label: string
  onPick: () => void
  repository?: Repository
}) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-pressed={chosen}
      onClick={onPick}
      className={cn(
        'rounded-thumb flex min-h-28 min-w-0 flex-col p-3 text-left transition-colors',
        chosen
          ? 'bg-selected text-on-selected'
          : 'bg-secondary text-text hover:bg-secondary-hover',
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
          className={cn('mt-auto truncate pt-2 font-mono text-[0.7rem]', !chosen && 'text-text-muted')}
        >
          {facts(repository)}
        </span>
      )}
    </button>
  )
}

/** The repository as a field that opens into tiles, in place. */
export function RepositoryPicker({
  value,
  onChange,
}: {
  value: string
  onChange: (fullName: string) => void
}) {
  const query = useRepositoriesQuery()
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const all = query.data ?? []
  const current = all.find((row) => row.full_name === value)
  const shown = all.filter((row) =>
    `${row.full_name} ${row.description}`.toLowerCase().includes(search.trim().toLowerCase()),
  )
  const pick = (fullName: string) => {
    onChange(fullName)
    setOpen(false)
    setSearch('')
  }

  return (
    <div className="field-label">
      <span>GitHub repository (optional)</span>
      <button
        type="button"
        aria-expanded={open}
        aria-label={`Repository: ${value || 'none'}`}
        onClick={() => setOpen(!open)}
        className="field flex h-auto min-h-11 w-full items-center gap-3 py-2 text-left"
      >
        <span className="min-w-0 flex-1">
          <span className="block truncate">{value || 'Choose a repository'}</span>
          {current && (
            <span className="text-text-muted block truncate text-xs font-normal">
              {facts(current)}
            </span>
          )}
        </span>
        <ChevronDown
          aria-hidden="true"
          className={cn('size-4 shrink-0 transition-transform', open && 'rotate-180')}
        />
      </button>
      {open && (
        <div className="flex flex-col gap-3">
          {query.isPending ? (
            <CoreLoader variant="inline" size={44} label="Asking GitHub for your repositories" />
          ) : query.isError ? (
            <>
              <InlineError>{query.error.message}</InlineError>
              <Link to="/settings" className="text-gold-text text-xs underline underline-offset-4">
                Open Settings
              </Link>
              {value && <Tile chosen={false} label="No repository" onPick={() => pick('')} />}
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
                {!search && (
                  <Tile chosen={!value} label="No repository" onPick={() => pick('')} />
                )}
                {shown.map((row) => (
                  <Tile
                    key={row.full_name}
                    chosen={row.full_name === value}
                    label={row.full_name}
                    repository={row}
                    onPick={() => pick(row.full_name)}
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
      )}
    </div>
  )
}
