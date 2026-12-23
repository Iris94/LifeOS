import { useState } from 'react'
import { useSearchParams } from 'react-router'

import { InlineError } from '@/components/feedback/InlineError'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { Skeleton } from '@/components/ui/skeleton'
import { AddCardButton } from '@/components/widgets/AddCardButton'
import { CardButton } from '@/components/widgets/CardButton'
import { useHuntsQuery } from './api'
import { KIND_LABELS, scheduleLine, STATUS_LABELS } from './display'
import { HuntDetail } from './HuntDetail'
import { HuntModal } from './HuntModal'
import type { Hunt } from './schemas'

function HuntCard({ hunt, onOpen }: { hunt: Hunt; onOpen: () => void }) {
  const news = hunt.last_run_failed
    ? 'The last run failed'
    : hunt.waiting_question_id
      ? 'The agent asks a question'
      : hunt.new_count > 0
        ? `${hunt.new_count} new result${hunt.new_count === 1 ? '' : 's'}`
        : null
  return (
    <CardButton onClick={onOpen}>
      <span className="flex w-full flex-col">
        <span className="font-heading text-text line-clamp-2 text-base leading-tight font-semibold">
          {hunt.title}
        </span>
        <span className="text-text-muted mt-1 font-mono text-[0.7rem]">
          {[KIND_LABELS[hunt.kind], STATUS_LABELS[hunt.status], scheduleLine(hunt)]
            .filter(Boolean)
            .join(' • ')}
        </span>
      </span>
      <span className="text-text-muted mt-3 line-clamp-3 text-sm">
        {(hunt.progress_md || hunt.description).replace(/^\s*[-+] |[#*`>]/gm, '')}
      </span>
      {news && <span className="text-gold-text mt-auto pt-3 text-sm font-medium">{news}</span>}
    </CardButton>
  )
}

/** Standing searches, from job hunts to deals. One is opened in place
 * of the cards; results arrive only on each hunt's own schedule. */
export function HuntPage() {
  const huntsQuery = useHuntsQuery()
  const [params, setParams] = useSearchParams()
  const [editing, setEditing] = useState<Hunt | 'new' | null>(null)
  const open = (id: string | null) => setParams(id ? { hunt: id } : {})

  const hunts = huntsQuery.data ?? []
  const current = hunts.find((hunt) => hunt.id === params.get('hunt'))
  const isDone = (hunt: Hunt) => hunt.status === 'done'
  const finished = hunts.filter(isDone)
  const unfinished = hunts.filter((hunt) => !isDone(hunt))
  const cards = (rows: Hunt[]) =>
    rows.map((hunt) => <HuntCard key={hunt.id} hunt={hunt} onOpen={() => open(hunt.id)} />)

  return (
    <PageContainer grid>
      {current ? (
        <HuntDetail
          key={current.id}
          hunt={current}
          onBack={() => open(null)}
          onEdit={() => setEditing(current)}
        />
      ) : (
        <>
          <div className="button-card-grid col-span-12">
            <AddCardButton title="Add hunt" onClick={() => setEditing('new')} />
          </div>
          <PageSection title="Hunts" className="col-span-12">
            {huntsQuery.isError && (
              <InlineError className="mb-3">
                Could not load hunts ({huntsQuery.error.message}).
              </InlineError>
            )}
            <div className="button-card-grid" aria-busy={huntsQuery.isPending}>
              {huntsQuery.isPending ? (
                <Skeleton className="bg-secondary h-44 w-full" />
              ) : (
                cards(unfinished)
              )}
            </div>
            {huntsQuery.isSuccess && unfinished.length === 0 && (
              <p className="text-text-muted text-sm">No open hunts.</p>
            )}
          </PageSection>
          {finished.length > 0 && (
            <PageSection title="Finished" className="col-span-12">
              <div className="button-card-grid">{cards(finished)}</div>
            </PageSection>
          )}
        </>
      )}

      {editing && (
        <HuntModal
          hunt={editing === 'new' ? undefined : editing}
          onClose={(saved) => {
            setEditing(null)
            if (saved) open(saved.id)
          }}
        />
      )}
    </PageContainer>
  )
}
