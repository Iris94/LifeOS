import { useEffect, useRef, useState } from 'react'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { TriangleMark } from '@/components/brand/TriangleMark'
import { AgentAvatar } from '@/components/agent/AgentAvatar'
import { DomainAvatar } from '@/components/agent/DomainAvatar'
import { agentColorValue } from '@/components/agent/agentAppearance'
import { identityText } from '@/components/widgets/facet'
import { useAgentsQuery } from '@/features/settings/api'
import { Skeleton } from '@/components/ui/skeleton'
import { InlineError } from '@/components/feedback/InlineError'
import { formatDayMonth } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useCouncilQuery, useMarkCouncilSeenMutation } from './api'
import type { CouncilMessage } from './schemas'

/** Fallback colours when an agent has no colour key of its own. */
const DOMAIN_COLORS: Record<string, string> = {
  body: 'var(--tag-amber)',
  finances: 'var(--tag-violet)',
  car: 'var(--tag-orange)',
  goals: 'var(--tag-rose)',
  schedule: 'var(--tag-blue)',
  projects: 'var(--tag-petrol)',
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
  color: string
}

/** One seat at the table: Neuro's core or the worker's domain avatar. */
function Seat({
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
        'flex flex-col items-center gap-1.5 transition-opacity duration-200 motion-reduce:transition-none',
        dimmed && 'opacity-40',
      )}
    >
      {isNeuro ? (
        <AgentAvatar size={72} state={active ? 'speaking' : 'idle'} />
      ) : (
        <DomainAvatar domain={participant.domain} color={participant.color} size={2.75} />
      )}
      <span
        className={cn(
          'cut-sm px-2 py-0.5 text-xs font-semibold',
          active ? 'bg-selected text-on-selected' : 'text-text',
        )}
      >
        {participant.name}
      </span>
      {participant.domain && (
        <span className="font-heading text-text-muted text-[10px] tracking-[0.16em] uppercase">
          {participant.domain}
        </span>
      )}
    </button>
  )
}

/** A transcript line: the speaker's avatar beside a flat chat-style bubble. */
function Line({ message, participant }: { message: CouncilMessage; participant?: Participant }) {
  const isNeuro = message.agent_slug === 'neuro'
  const color = isNeuro ? 'var(--gold)' : (participant?.color ?? 'var(--btn-2)')
  return (
    <div className="flex items-start gap-3">
      <span className="mt-1 shrink-0">
        {isNeuro ? (
          <AgentAvatar size={36} state="idle" />
        ) : (
          <DomainAvatar domain={message.domain} color={color} size={1.75} />
        )}
      </span>
      <div
        className="bg-bubble rounded-r-chat laptop:max-w-[80%] min-w-0 border-l-[3px] px-4 py-3"
        style={{ borderLeftColor: color }}
      >
        <p className="flex flex-wrap items-baseline gap-x-2 text-xs">
          <span
            className="font-semibold"
            style={{ color: isNeuro ? 'var(--gold-text)' : identityText(color) }}
          >
            {message.agent_name}
          </span>
          <span className="font-heading text-text-muted text-[10px] tracking-[0.16em] uppercase">
            {KIND_LABELS[message.kind]}
          </span>
        </p>
        <p className="text-text mt-1 text-sm leading-relaxed whitespace-pre-wrap">
          {message.text_bs || message.text}
        </p>
      </div>
    </div>
  )
}

/** Seat position (percent of the stage) for worker `index` of `count`,
 * evenly around an ellipse, starting at the top. */
function seat(index: number, count: number) {
  const angle = -Math.PI / 2 + (index * 2 * Math.PI) / Math.max(count, 1)
  return { x: 50 + 38 * Math.cos(angle), y: 50 + 38 * Math.sin(angle) }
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
  const agentsQuery = useAgentsQuery()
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
            next council happens, it will appear here — and on the Overview first.
          </p>
        </div>
      </PageContainer>
    )
  }

  const participants: Participant[] = []
  for (const message of council.messages) {
    if (!participants.some((p) => p.slug === message.agent_slug)) {
      const agent = agentsQuery.data?.find((a) => a.slug === message.agent_slug)
      participants.push({
        slug: message.agent_slug,
        name: message.agent_name,
        domain: message.domain,
        color:
          agentColorValue(agent?.color_key) ??
          (message.domain ? DOMAIN_COLORS[message.domain] : undefined) ??
          'var(--btn-2)',
      })
    }
  }
  const neuro = participants.find((p) => p.slug === 'neuro')
  const workers = participants.filter((p) => p.slug !== 'neuro')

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

        {/* Round table: Neuro chairs from the middle of a hexagonal table,
            the workers sit evenly around it, each tied to the chair by a
            line in their colour (solid while their lines are shown). */}
        <div className="laptop:h-80 relative h-72 w-full" aria-label="Council participants">
          <svg
            aria-hidden="true"
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            className="absolute inset-0 size-full"
          >
            <polygon
              points="50,22 74,36 74,64 50,78 26,64 26,36"
              fill="none"
              stroke="var(--gold-700)"
              strokeWidth={1}
              vectorEffect="non-scaling-stroke"
            />
            <polygon
              points="50,30 67,40 67,60 50,70 33,60 33,40"
              fill="none"
              stroke="var(--avatar-ring)"
              strokeWidth={1}
              strokeDasharray="3 5"
              vectorEffect="non-scaling-stroke"
            />
            {workers.map((participant, index) => {
              const { x, y } = seat(index, workers.length)
              const on = filterSlug === participant.slug
              return (
                <line
                  key={participant.slug}
                  x1={50}
                  y1={50}
                  x2={x}
                  y2={y}
                  stroke={participant.color}
                  strokeWidth={on ? 2 : 1}
                  strokeDasharray={on ? undefined : '4 6'}
                  vectorEffect="non-scaling-stroke"
                />
              )
            })}
          </svg>
          {neuro && (
            <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2">
              <Seat
                participant={neuro}
                active={filterSlug === 'neuro'}
                dimmed={filterSlug !== null && filterSlug !== 'neuro'}
                onClick={() => setFilterSlug(filterSlug === 'neuro' ? null : 'neuro')}
              />
            </div>
          )}
          {workers.map((participant, index) => {
            const { x, y } = seat(index, workers.length)
            return (
              <div
                key={participant.slug}
                className="absolute -translate-x-1/2 -translate-y-1/2"
                style={{ left: `${x}%`, top: `${y}%` }}
              >
                <Seat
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
          <div className="bg-bubble border-gold rounded-r-chat border-l-[3px] px-5 py-4">
            <p className="section-label text-gold-text mb-2">Council conclusion</p>
            <p className="text-text text-base leading-relaxed">
              {council.summary_bs || council.summary}
            </p>
          </div>
        )}

        {rounds.map((round) => {
          const lines = visible.filter((m) => m.round === round)
          if (lines.length === 0) return null
          return (
            <section key={round}>
              <PageSection title={ROUND_TITLES[round] ?? `Round ${round}`} />
              <div className="flex flex-col gap-5">
                {lines.map((message, index) => (
                  <Line
                    key={`${round}-${index}-${message.agent_slug}`}
                    message={message}
                    participant={participants.find((p) => p.slug === message.agent_slug)}
                  />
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
