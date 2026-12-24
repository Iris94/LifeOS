import { useMemo, useState } from 'react'
import { ArrowLeft, Crosshair, Pencil, Star, Trash2 } from 'lucide-react'

import { agentColorValue } from '@/components/agent/agentAppearance'
import { DomainAvatar } from '@/components/agent/DomainAvatar'
import { MarkdownText } from '@/components/data/MarkdownText'
import { InlineError } from '@/components/feedback/InlineError'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import {
  useAcceptProposalMutation,
  useProposalsQuery,
  useRejectProposalMutation,
} from '@/features/briefing/api'
import { ProposalModal } from '@/features/briefing/ProposalModal'
import type { AgentProposal } from '@/features/briefing/schemas'
import { CopyButton } from '@/features/projects/CopyButton'
import { useAgentsQuery } from '@/features/settings/api'
import { formatDayMonth } from '@/lib/format'
import {
  useDeleteHuntMutation,
  useHuntEntriesQuery,
  useSetEntryStatusMutation,
  useUpdateHuntMutation,
} from './api'
import { cadenceLabel, KIND_LABELS, localDay, priceLine, STATUS_LABELS } from './display'
import type { Hunt, HuntEntry, HuntEntryStatus } from './schemas'

const FILTERS: { value: HuntEntryStatus | 'all'; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'new', label: 'New' },
  { value: 'starred', label: 'Starred' },
  { value: 'seen', label: 'Seen' },
  { value: 'dismissed', label: 'Dismissed' },
  { value: 'archived', label: 'Archived' },
]

function HuntQuestion({ proposal }: { proposal: AgentProposal }) {
  const accept = useAcceptProposalMutation()
  const reject = useRejectProposalMutation()
  const [answer, setAnswer] = useState('')
  const busy = accept.isPending || reject.isPending
  const error = accept.error ?? reject.error
  return (
    <div className="flex flex-col gap-2">
      <p className="text-text text-sm">{String(proposal.payload.question ?? '')}</p>
      <Textarea
        aria-label="Answer"
        rows={3}
        maxLength={4000}
        value={answer}
        onChange={(event) => setAnswer(event.target.value)}
        placeholder="Your answer sharpens the searches"
      />
      <div className="flex justify-end gap-2">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          disabled={busy}
          onClick={() => reject.mutate(proposal.id)}
        >
          Do not ask again
        </Button>
        <Button
          type="button"
          variant="primary"
          size="sm"
          disabled={busy || !answer.trim()}
          onClick={() => accept.mutate({ id: proposal.id, answer: { text: answer.trim() } })}
        >
          Answer
        </Button>
      </div>
      {error && <InlineError>Could not save this answer ({error.message}).</InlineError>}
    </div>
  )
}

function EntryRow({ hunt, entry }: { hunt: Hunt; entry: HuntEntry }) {
  const setStatus = useSetEntryStatusMutation()
  const busy = setStatus.isPending
  const contact = [
    entry.contact_name &&
      `${entry.contact_name}${entry.contact_title ? ` · ${entry.contact_title}` : ''}`,
    entry.contact_email,
    entry.contact_phone,
  ].filter(Boolean)
  const price = priceLine(entry.price_amount, entry.price_currency)
  return (
    <li className="border-table-line flex flex-col gap-1 border-b py-3 last:border-b-0">
      <div className="flex items-start gap-2">
        <a
          href={entry.url}
          target="_blank"
          rel="noreferrer"
          className="text-gold-text min-w-0 flex-1 text-sm font-medium underline-offset-4 hover:underline"
        >
          {entry.title}
        </a>
        <span className="text-text-muted shrink-0 text-xs">
          {entry.status === 'new' ? 'New' : entry.status}
          {entry.seen_count > 1 ? ` · seen ×${entry.seen_count}` : ''}
        </span>
      </div>
      <p className="text-text-muted text-xs">
        {[
          entry.org,
          entry.source_domain,
          entry.published_at && formatDayMonth(localDay(entry.published_at)),
          price,
        ]
          .filter(Boolean)
          .join(' • ')}
      </p>
      {entry.snippet && <p className="text-text-muted line-clamp-3 text-sm">{entry.snippet}</p>}
      {contact.length > 0 && (
        <p className="text-xs">
          {contact.join(' • ')}
          {entry.contact_url && (
            <>
              {' • '}
              <a
                href={entry.contact_url}
                target="_blank"
                rel="noreferrer"
                className="text-gold-text underline underline-offset-4"
              >
                Profile
              </a>
            </>
          )}
        </p>
      )}
      <div className="flex flex-wrap gap-1 pt-1">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          disabled={busy}
          aria-label={entry.status === 'starred' ? `Unstar ${entry.title}` : `Star ${entry.title}`}
          onClick={() =>
            setStatus.mutate({
              huntId: hunt.id,
              entryId: entry.id,
              status: entry.status === 'starred' ? 'seen' : 'starred',
            })
          }
        >
          <Star aria-hidden="true" className="size-3.5" />{' '}
          {entry.status === 'starred' ? 'Starred' : 'Star'}
        </Button>
        {entry.status === 'new' && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={() => setStatus.mutate({ huntId: hunt.id, entryId: entry.id, status: 'seen' })}
          >
            Mark seen
          </Button>
        )}
        {entry.status !== 'dismissed' && entry.status !== 'archived' && (
          <ConfirmButton
            variant="ghost"
            size="sm"
            confirmLabel="Dismiss?"
            disabled={busy}
            onConfirm={() =>
              setStatus.mutate({ huntId: hunt.id, entryId: entry.id, status: 'dismissed' })
            }
          >
            Dismiss
          </ConfirmButton>
        )}
      </div>
    </li>
  )
}

/** One standing search, in place of the cards. */
export function HuntDetail({
  hunt,
  onBack,
  onEdit,
}: {
  hunt: Hunt
  onBack: () => void
  onEdit: () => void
}) {
  const remove = useDeleteHuntMutation()
  const update = useUpdateHuntMutation()
  const entriesQuery = useHuntEntriesQuery(hunt.id)
  const proposals = useProposalsQuery('pending')
  const accepted = useProposalsQuery('applied')
  const agents = useAgentsQuery()
  const [filter, setFilter] = useState<HuntEntryStatus | 'all'>('all')
  const [reviewing, setReviewing] = useState<AgentProposal | null>(null)

  const agent = agents.data?.find((row) => row.domain === 'hunt')
  const mine = (proposals.data ?? []).filter((row) => row.payload.hunt_id === hunt.id)
  const questions = mine.filter((row) => row.kind === 'hunt_question')
  const outreach = mine.filter((row) => row.kind === 'hunt_outreach')
  const emails = (accepted.data ?? []).filter(
    (row) => row.kind === 'hunt_outreach' && row.payload.hunt_id === hunt.id,
  )
  const entries = useMemo(() => {
    const rows = entriesQuery.data ?? []
    return filter === 'all' ? rows : rows.filter((row) => row.status === filter)
  }, [entriesQuery.data, filter])
  const counts = useMemo(() => {
    const rows = entriesQuery.data ?? []
    return FILTERS.map(({ value }) => ({
      value,
      count: value === 'all' ? rows.length : rows.filter((row) => row.status === value).length,
    }))
  }, [entriesQuery.data])

  const facts: [string, string][] = [
    ['Kind', KIND_LABELS[hunt.kind]],
    ['Status', STATUS_LABELS[hunt.status]],
    ['Cadence', cadenceLabel(hunt)],
    ['Next run', hunt.next_due_at ? formatDayMonth(localDay(hunt.next_due_at)) : '—'],
    ['New results', String(hunt.new_count)],
  ]

  return (
    <>
      <div className="laptop:pr-24 col-span-12 flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="-ml-2"
          aria-label="All hunts"
          onClick={onBack}
        >
          <ArrowLeft />
        </Button>
        <span className="bg-secondary text-text flex size-11 shrink-0 items-center justify-center rounded-lg">
          <Crosshair aria-hidden="true" className="size-5" />
        </span>
        <h2 className="font-heading text-text line-clamp-2 min-w-0 flex-1 text-xl font-semibold">
          {hunt.title}
        </h2>
        <span className="ml-auto flex gap-1">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="action-edit"
            aria-label={`Edit ${hunt.title}`}
            onClick={onEdit}
          >
            <Pencil />
          </Button>
          <ConfirmButton
            variant="ghost"
            size="icon"
            className="action-delete"
            aria-label={`Delete ${hunt.title}`}
            confirmLabel="Delete this hunt?"
            disabled={remove.isPending}
            onConfirm={() => remove.mutate(hunt.id, { onSuccess: onBack })}
          >
            <Trash2 />
          </ConfirmButton>
        </span>
      </div>
      {remove.isError && (
        <InlineError className="col-span-12">
          Could not delete the hunt ({remove.error.message}).
        </InlineError>
      )}

      <GlassPanel as="section" padding="none" aria-label="Facts" className="col-span-12">
        <dl className="laptop:grid-cols-5 grid grid-cols-2">
          {facts.map(([label, value]) => (
            <div
              key={label}
              className="border-table-line laptop:border-b-0 laptop:border-r max-laptop:last:col-span-2 min-w-0 border-b px-5 py-3 last:border-0"
            >
              <dt className="text-text-muted text-xs">{label}</dt>
              <dd className="text-text mt-0.5 truncate text-sm font-semibold">{value}</dd>
            </div>
          ))}
        </dl>
      </GlassPanel>

      <div className="laptop:col-span-7 desktop:col-span-8 col-span-12 flex flex-col gap-8">
        <PageSection title="Results">
          <div className="mb-2 flex flex-wrap gap-1" aria-label="Filter results">
            {FILTERS.map(({ value, label }) => {
              const count = counts.find((row) => row.value === value)?.count ?? 0
              return (
                <Button
                  key={value}
                  type="button"
                  variant={filter === value ? 'selected' : 'ghost'}
                  size="sm"
                  onClick={() => setFilter(value)}
                >
                  {label} ({count})
                </Button>
              )
            })}
          </div>
          {entriesQuery.isError ? (
            <InlineError>Could not load results ({entriesQuery.error.message}).</InlineError>
          ) : entriesQuery.isPending ? (
            <p className="text-text-muted text-sm">Loading results…</p>
          ) : entries.length === 0 ? (
            <p className="text-text-muted text-sm">
              No results here yet. The first scheduled run will fill this in.
            </p>
          ) : (
            <ul className="flex flex-col">
              {entries.map((entry) => (
                <EntryRow key={entry.id} hunt={hunt} entry={entry} />
              ))}
            </ul>
          )}
        </PageSection>
        {emails.length > 0 && (
          <PageSection title="Emails">
            <div className="flex flex-col gap-6">
              {emails.map(({ id, payload }) => (
                <article key={id} className="flex flex-col gap-2">
                  <div className="flex items-start gap-3">
                    <h3 className="text-text min-w-0 flex-1 text-sm font-semibold">
                      {String(payload.subject ?? '')}
                    </h3>
                    <CopyButton text={String(payload.draft ?? '')} label="Copy text" />
                  </div>
                  <p className="text-text text-sm leading-relaxed whitespace-pre-line">
                    {String(payload.draft ?? '')}
                  </p>
                </article>
              ))}
            </div>
          </PageSection>
        )}
        {hunt.description && (
          <PageSection title="What it is">
            <p className="text-text text-sm leading-relaxed whitespace-pre-line">
              {hunt.description}
            </p>
          </PageSection>
        )}
      </div>

      <GlassPanel className="laptop:col-span-5 desktop:col-span-4 col-span-12 flex flex-col gap-5 self-start">
        <div className="flex items-center gap-3">
          <DomainAvatar domain="hunt" color={agentColorValue(agent?.color_key)} size={2} />
          <h2 className="font-heading text-text text-base font-semibold">
            {agent?.name ?? 'Hunt agent'}
          </h2>
        </div>
        <section aria-label="Schedule" className="flex flex-col gap-2">
          <p className="text-text text-sm">{cadenceLabel(hunt)}</p>
          <p className="text-text-muted text-xs">
            {[
              hunt.next_due_at && `Next run ${formatDayMonth(localDay(hunt.next_due_at))}`,
              hunt.last_run_at && `Last run ${formatDayMonth(localDay(hunt.last_run_at))}`,
            ]
              .filter(Boolean)
              .join(' • ') || 'No run yet.'}
          </p>
          {hunt.last_run_note && (
            <p
              role={hunt.last_run_failed ? 'alert' : undefined}
              className={
                hunt.last_run_failed ? 'text-gold-text text-sm' : 'text-text-muted text-sm'
              }
            >
              {hunt.last_run_failed
                ? `The last run failed: ${hunt.last_run_note}`
                : `Last run: ${hunt.last_run_note}`}
            </p>
          )}
          {hunt.status !== 'done' && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={update.isPending}
              onClick={() =>
                update.mutate({
                  id: hunt.id,
                  body: { status: hunt.status === 'active' ? 'paused' : 'active' },
                })
              }
            >
              {hunt.status === 'active' ? 'Pause hunt' : 'Resume hunt'}
            </Button>
          )}
          {update.isError && (
            <InlineError>Could not change the hunt ({update.error.message}).</InlineError>
          )}
        </section>
        {questions.length > 0 && (
          <div className="flex flex-col gap-2">
            <h3 className="text-text-muted text-xs">{agent?.name ?? 'Hunt agent'} asks</h3>
            {questions.map((proposal) => (
              <HuntQuestion key={proposal.id} proposal={proposal} />
            ))}
          </div>
        )}
        {outreach.length > 0 && (
          <section aria-label="Recommendations" className="flex flex-col gap-2">
            <h3 className="text-text-muted text-xs">Recommendations</h3>
            {outreach.map((proposal) => (
              <div key={proposal.id} className="flex items-center gap-2">
                <span className="text-text min-w-0 flex-1 truncate text-sm">{proposal.title}</span>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  onClick={() => setReviewing(proposal)}
                >
                  Review
                </Button>
              </div>
            ))}
          </section>
        )}
        {hunt.progress_md && (
          <PageSection title="Where it stands">
            <MarkdownText>{hunt.progress_md}</MarkdownText>
          </PageSection>
        )}
      </GlassPanel>

      {reviewing && <ProposalModal proposal={reviewing} onClose={() => setReviewing(null)} />}
    </>
  )
}
