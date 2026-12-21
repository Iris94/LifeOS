import { useEffect, useRef, useState } from 'react'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { TriangleMark } from '@/components/brand/TriangleMark'
import { AgentAvatar } from '@/components/agent/AgentAvatar'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { Skeleton } from '@/components/ui/skeleton'
import { InlineError } from '@/components/feedback/InlineError'
import { formatDayMonth } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useCouncilQuery, useMarkCouncilSeenMutation } from './api'
import type { CouncilMessage } from './schemas'

const DOMAIN_COLORS: Record<string, string> = {
  body: 'var(--chart-3)',
  finances: 'var(--chart-4)',
  car: 'var(--chart-1)',
  goals: 'var(--chart-5)',
  schedule: 'var(--chart-6)',
}

const KIND_LABELS: Record<CouncilMessage['kind'], string> = {
  opening: 'Opening',
  statement: 'Statement',
  interjection: 'Interjection',
  response: 'Response',
  closing: 'Closing',
}

const ROUND_TITLES: Record<number, string> = {
  1: 'Round 1 — Opening statements',
  2: 'Round 2 — Discussion',
  3: 'Round 3 — Closing',
}

interface Participant {
  slug: string
  name: string
  domain: string | null
}

function ParticipantBadge({
  participant,
  active,
  dimmed,
  onClick,
}: {
  participant: Participant
  active: boolean
  dimmed: boolean
  onClick: () => void
}) {
  const isNeuro = participant.slug === 'neuro'
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        'flex flex-col items-center gap-1 transition-opacity duration-200 motion-reduce:transition-none',
        dimmed && 'opacity-40',
      )}
    >
      {isNeuro ? (
        <AgentAvatar size={56} state={active ? 'speaking' : 'idle'} />
      ) : (
        <span
          className="cut-sm flex size-14 items-center justify-center text-lg font-bold text-white"
          style={{
            backgroundColor:
              participant.domain && DOMAIN_COLORS[participant.domain]
                ? DOMAIN_COLORS[participant.domain]
                : 'var(--gold)',
          }}
        >
          {participant.name.slice(0, 1)}
        </span>
      )}
      <span className="text-text text-xs font-semibold">{participant.name}</span>
      {participant.domain && (
        <span className="text-text-muted text-[11px] capitalize">{participant.domain}</span>
      )}
    </button>
  )
}

/**
 * Council route: the round-table transcript, read-only. It exists only
 * while a council is on stage (unseen ones stay until opened; viewed
 * ones leave three days after viewing). Opening this page marks the
 * session viewed. Clicking a participant filters the transcript to
 * their lines.
 */
export function CouncilPage() {
  const councilQuery = useCouncilQuery()
  const markSeen = useMarkCouncilSeenMutation()
  const [filterSlug, setFilterSlug] = useState<string | null>(null)
  const markedId = useRef<string | null>(null)

  const council = councilQuery.data ?? null

  useEffect(() => {
    if (council && !council.viewed_at && markedId.current !== council.id) {
      markedId.current = council.id
      markSeen.mutate(council.id)
    }
    // One mark per session id; council identity is the trigger.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [council?.id, council?.viewed_at])

  if (councilQuery.isPending) {
    return (
      <PageContainer>
        <Skeleton className="h-64 w-full" />
        <Skeleton className="mt-4 h-40 w-full" />
      </PageContainer>
    )
  }

  if (councilQuery.isError) {
    return (
      <PageContainer>
        <InlineError>Could not load the council session.</InlineError>
      </PageContainer>
    )
  }

  if (!council) {
    return (
      <PageContainer>
        <div className="flex min-h-[50dvh] flex-col items-center justify-center gap-3 text-center">
          <TriangleMark size={40} className="text-gold" />
          <p className="text-text text-lg font-semibold">The council is not in session.</p>
          <p className="text-text-muted max-w-md text-sm">
            Every 75–105 days Neuro convenes all agents around the table. When the
            next council happens, it will appear here — and in your briefing first.
          </p>
        </div>
      </PageContainer>
    )
  }

  const participants: Participant[] = []
  for (const message of council.messages) {
    if (!participants.some((p) => p.slug === message.agent_slug)) {
      participants.push({
        slug: message.agent_slug,
        name: message.agent_name,
        domain: message.domain,
      })
    }
  }
  participants.sort((a, b) => (a.slug === 'neuro' ? -1 : b.slug === 'neuro' ? 1 : 0))

  const rounds = [...new Set(council.messages.map((m) => m.round))].sort((a, b) => a - b)
  const visible = filterSlug
    ? council.messages.filter((m) => m.agent_slug === filterSlug)
    : council.messages

  return (
    <PageContainer>
      <div className="flex flex-col gap-4">
        <p className="text-text-muted text-sm">
          {council.title_bs || council.title} · {formatDayMonth(council.created_at.slice(0, 10))} ·
          read-only transcript
        </p>

        {/* Round table: participants seated around an ellipse, Neuro at top. */}
        <div className="relative h-64 w-full laptop:h-72" aria-label="Council participants">
          <div className="border-edge absolute top-1/2 left-1/2 size-40 -translate-x-1/2 -translate-y-1/2 rounded-full border laptop:size-48" />
          <div className="absolute top-1/2 left-1/2 max-w-32 -translate-x-1/2 -translate-y-1/2 text-center">
            <TriangleMark size={22} className="text-gold mx-auto" />
          </div>
          {participants.map((participant, index) => {
            const angle = -Math.PI / 2 + (index * 2 * Math.PI) / participants.length
            const x = 50 + 40 * Math.cos(angle)
            const y = 50 + 36 * Math.sin(angle)
            return (
              <div
                key={participant.slug}
                className="absolute -translate-x-1/2 -translate-y-1/2"
                style={{ left: `${x}%`, top: `${y}%` }}
              >
                <ParticipantBadge
                  participant={participant}
                  active={filterSlug === participant.slug}
                  dimmed={filterSlug !== null && filterSlug !== participant.slug}
                  onClick={() =>
                    setFilterSlug(filterSlug === participant.slug ? null : participant.slug)
                  }
                />
              </div>
            )
          })}
        </div>

        {council.summary && (
          <GlassPanel variant="card" className="p-4">
            <p className="text-text-muted mb-1 text-xs font-semibold tracking-wider uppercase">
              Council conclusion
            </p>
            <p className="text-text text-base">{council.summary_bs || council.summary}</p>
          </GlassPanel>
        )}

        {rounds.map((round) => {
          const lines = visible.filter((m) => m.round === round)
          if (lines.length === 0) return null
          return (
            <section key={round}>
              <PageSection title={ROUND_TITLES[round] ?? `Round ${round}`} />
              <div className="flex flex-col gap-3">
                {lines.map((message, index) => (
                  <div
                    key={`${round}-${index}-${message.agent_slug}`}
                    className={cn(
                      'border-l-2 py-1 pl-3',
                      message.agent_slug === 'neuro' ? 'border-gold' : 'border-edge',
                    )}
                  >
                    <p className="text-text-muted text-xs">
                      <span className="text-text font-semibold">{message.agent_name}</span>
                      {' · '}
                      {KIND_LABELS[message.kind]}
                      {message.domain ? ` · ${message.domain}` : ''}
                    </p>
                    <p className="text-text mt-0.5 text-base whitespace-pre-wrap">
                      {message.text_bs || message.text}
                    </p>
                  </div>
                ))}
              </div>
            </section>
          )
        })}

        {visible.length === 0 && (
          <p className="text-text-muted text-sm">No lines from this participant.</p>
        )}
      </div>
    </PageContainer>
  )
}
