import { useState } from 'react'
import { parseISO } from 'date-fns'
import { Link } from 'react-router'

import { AgentAvatar } from '@/components/agent/AgentAvatar'
import { agentColorValue } from '@/components/agent/agentAppearance'
import { DomainAvatar } from '@/components/agent/DomainAvatar'
import { InlineError } from '@/components/feedback/InlineError'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useProposalsQuery, useUnreadReportsQuery } from '@/features/briefing/api'
import { KIND_LABELS } from '@/features/briefing/kinds'
import { ProposalModal } from '@/features/briefing/ProposalModal'
import type { AgentProposal } from '@/features/briefing/schemas'
import { useModifyProposal } from '@/features/briefing/useModifyProposal'
import { useCurrentKmQueries, useVehiclesQuery } from '@/features/car/api'
import { useCouncilQuery } from '@/features/council/api'
import { useOverviewQuery } from '@/features/finances/api'
import { DOMAIN_HUES } from '@/features/finances/display'
import { initialAnswer } from '@/features/finances/question'
import { useGoalsQuery } from '@/features/goals/api'
import { useProjectsQuery } from '@/features/projects/api'
import { ProjectMark } from '@/features/projects/ProjectMark'
import type { Project } from '@/features/projects/schemas'
import { useScheduleEventsQuery, useScheduleNotesQuery } from '@/features/schedule/api'
import type { ScheduleEvent } from '@/features/schedule/schemas'
import { useAgentsQuery } from '@/features/settings/api'
import { formatDayMonth } from '@/lib/format'
import { useBriefingQuery, useMarkEventsSeenMutation } from './api'
import { buildActions, dueText, upcomingEvents, type ActionItem } from './overviewItems'
import { AmountLead, DateLeaf, OverviewRow, UpcomingRow } from './OverviewRow'
import { ReadingNote } from './ReadingNote'
import {
  GoalActions,
  MoneyActions,
  NoteActions,
  ProjectActions,
  ProposalActions,
  RegistrationActions,
  ServiceActions,
} from './RowActions'

const EVENT_LABELS: Record<ScheduleEvent['kind'], string> = {
  event: 'Event',
  birthday: 'Birthday',
  deadline: 'Deadline',
  appointment: 'Appointment',
  reminder: 'Reminder',
}

type DomainLook = (domain: string) => { color: string; agentName: string | null }

function ActionRow({
  item,
  featured,
  look,
  projects,
  onOpenProposal,
  onModifyProposal,
}: {
  item: ActionItem
  featured: boolean
  look: DomainLook
  projects?: Project[]
  onOpenProposal: (proposal: AgentProposal) => void
  onModifyProposal: (proposal: AgentProposal) => void
}) {
  const due = dueText(item.days)
  const main = featured ? 'primary' : 'secondary'
  switch (item.type) {
    case 'money':
      return (
        <OverviewRow
          color={look('finances').color}
          lead={<AmountLead value={item.row.amount} unit="KM" />}
          title={item.row.title}
          meta={`${item.row.type === 'income' ? 'Expected income' : 'Unpaid bill'}, ${due}`}
          actions={<MoneyActions main={main} row={item.row} />}
        />
      )
    case 'proposal': {
      const { proposal } = item
      const { color, agentName } = look(proposal.domain)
      const { amount } = proposal.payload
      const project = projects?.find((row) => row.id === proposal.payload.project_id)
      const answer = initialAnswer(proposal.payload)
      return (
        <OverviewRow
          color={color}
          lead={
            // A question about money shows how much it is about.
            proposal.kind === 'finance_question' && typeof amount === 'number' ? (
              <AmountLead value={amount} unit="KM" />
            ) : project ? (
              <ProjectMark title={project.title} color={project.color_key} />
            ) : (
              <DomainAvatar domain={proposal.domain} color={color} size={2.25} />
            )
          }
          title={proposal.title}
          meta={`${KIND_LABELS[proposal.kind]}${agentName ? ` from ${agentName}` : ''}, ${formatDayMonth(proposal.created_at.slice(0, 10))}${
            // The button may cut a long category; here it is always whole.
            answer && 'category' in answer ? `. Suggested: ${answer.category}` : ''
          }`}
          actions={
            <ProposalActions
              main={main}
              proposal={proposal}
              onOpen={() => onOpenProposal(proposal)}
              onModify={() => onModifyProposal(proposal)}
            />
          }
        />
      )
    }
    case 'goal': {
      const { color } = look('goals')
      const offered = item.extension?.payload.new_target_date
      return (
        <OverviewRow
          color={color}
          lead={<DateLeaf date={parseISO(item.targetDate)} color={color} />}
          title={item.goal.title}
          meta={`Goal deadline, ${due}${
            typeof offered === 'string' ? `. Suggested: ${formatDayMonth(offered)}` : ''
          }`}
          actions={<GoalActions main={main} goal={item.goal} extension={item.extension} />}
        />
      )
    }
    case 'project': {
      const { color } = look('projects')
      return (
        <OverviewRow
          color={color}
          lead={<DateLeaf date={parseISO(item.targetDate)} color={color} />}
          title={item.project.title}
          meta={`Project, ${due}`}
          actions={<ProjectActions main={main} project={item.project} />}
        />
      )
    }
    case 'registration': {
      const { color } = look('car')
      return (
        <OverviewRow
          color={color}
          lead={<DateLeaf date={parseISO(item.expires)} color={color} />}
          title={`${item.vehicle.make} ${item.vehicle.model} registration`}
          meta={item.days < 0 ? `Expired, ${due}` : `Expires ${due}`}
          actions={<RegistrationActions main={main} vehicle={item.vehicle} />}
        />
      )
    }
    case 'service':
      return (
        <OverviewRow
          color={look('car').color}
          lead={<AmountLead value={item.overdueKm} unit="km over" />}
          title={`${item.vehicle.make} ${item.vehicle.model} small service`}
          meta={`Service, due at ${item.vehicle.next_service_km?.toLocaleString('en-US')} km`}
          actions={<ServiceActions main={main} vehicle={item.vehicle} currentKm={item.currentKm} />}
        />
      )
    case 'note': {
      const { color } = look('schedule')
      return (
        <OverviewRow
          color={color}
          lead={<DateLeaf date={parseISO(item.onDate)} color={color} />}
          title={item.note.text}
          meta={`Note, ${due}`}
          actions={<NoteActions main={main} note={item.note} />}
        />
      )
    }
  }
}

/**
 * Overview: the user's one inbox. "Needs action" holds what is late, due or
 * waiting for a decision and is solved in the row; "Coming up" is dates;
 * "To read" is text. The three look different on purpose (buttons, date
 * leaves, chat-like notes). Reading is confirmed by the user, never by
 * opening the page, because this is the page the app opens on.
 */
export function DashboardPage() {
  const agentsQuery = useAgentsQuery()
  const overviewQuery = useOverviewQuery()
  const proposalsQuery = useProposalsQuery('pending')
  const goalsQuery = useGoalsQuery()
  const projectsQuery = useProjectsQuery()
  const vehiclesQuery = useVehiclesQuery()
  const mileage = useCurrentKmQueries(vehiclesQuery.data ?? [])
  const notesQuery = useScheduleNotesQuery()
  const eventsQuery = useScheduleEventsQuery()
  const reportsQuery = useUnreadReportsQuery()
  const briefingQuery = useBriefingQuery()
  const councilQuery = useCouncilQuery()
  const markSeen = useMarkEventsSeenMutation()
  const modifyProposal = useModifyProposal()
  const [openProposal, setOpenProposal] = useState<AgentProposal | null>(null)

  const look: DomainLook = (domain) => {
    const agent = agentsQuery.data?.find((candidate) => candidate.domain === domain)
    return {
      color: agentColorValue(agent?.color_key) ?? DOMAIN_HUES[domain] ?? 'var(--tag-slate)',
      agentName: agent?.name ?? null,
    }
  }

  const [today] = useState(() => new Date())
  // The list waits for all of its sources: a row sliding in above another
  // would move a button out from under the pointer.
  const sources = {
    Finances: overviewQuery,
    proposals: proposalsQuery,
    Goals: goalsQuery,
    Projects: projectsQuery,
    Car: vehiclesQuery,
    notes: notesQuery,
  }
  const isLoadingActions =
    Object.values(sources).some((query) => query.isPending) || mileage.isLoading
  const failed = Object.entries(sources)
    .filter(([, query]) => query.isError)
    .map(([name]) => name)
  const actions = buildActions(
    {
      overview: overviewQuery.data,
      proposals: proposalsQuery.data,
      goals: goalsQuery.data,
      projects: projectsQuery.data,
      vehicles: vehiclesQuery.data,
      currentKm: mileage.currentKm,
      notes: notesQuery.data,
    },
    today,
  )

  const events = upcomingEvents(eventsQuery.data ?? [], today)
  const reports = reportsQuery.data ?? []
  const briefing = briefingQuery.data
  const briefingText =
    briefing && !briefing.message.startsWith('No new domain recommendations')
      ? briefing.message
      : ''
  const council = councilQuery.data && !councilQuery.data.viewed_at ? councilQuery.data : null
  const hasReading = Boolean(briefingText) || council !== null || reports.length > 0

  return (
    // The top padding keeps the content clear of Neuro's avatar in the header.
    <PageContainer grid className="laptop:pt-10">
      <PageSection title="Needs action" className="laptop:col-span-7 col-span-12">
        {isLoadingActions ? (
          <div className="flex flex-col gap-3" aria-busy="true">
            <Skeleton className="bg-secondary h-24 w-full" />
            <Skeleton className="bg-secondary h-16 w-full" />
            <Skeleton className="bg-secondary h-16 w-full" />
          </div>
        ) : (
          <>
            {failed.length > 0 && (
              <InlineError className="mb-3">
                Could not load {failed.join(', ')}. Something may be missing here.
              </InlineError>
            )}
            {actions.length > 0 ? (
              <ul className="@container">
                {actions.map((item, index) => (
                  <ActionRow
                    key={item.key}
                    item={item}
                    featured={index === 0}
                    look={look}
                    projects={projectsQuery.data}
                    onOpenProposal={setOpenProposal}
                    onModifyProposal={modifyProposal}
                  />
                ))}
              </ul>
            ) : (
              failed.length === 0 && (
                <p className="font-heading text-text text-xl font-medium">
                  All clear. Nothing needs you right now.
                </p>
              )
            )}
          </>
        )}
      </PageSection>

      <div className="laptop:col-span-5 col-span-12 flex flex-col gap-8">
        <PageSection title="Coming up">
          {eventsQuery.isPending ? (
            <Skeleton className="bg-secondary h-16 w-full" />
          ) : eventsQuery.isError ? (
            <InlineError>Could not load events ({eventsQuery.error.message}).</InlineError>
          ) : events.length === 0 ? (
            <p className="text-text-muted text-sm">No reminders for the days ahead.</p>
          ) : (
            <ul className="flex flex-col gap-4">
              {events.map(({ event, date, days }) => {
                const { color } = look(event.domain ?? 'schedule')
                return (
                  <UpcomingRow
                    key={event.id}
                    color={color}
                    date={date}
                    title={event.title}
                    meta={`${EVENT_LABELS[event.kind]}, ${dueText(days)}${
                      event.amount_bam != null
                        ? `, ${event.amount_bam.toLocaleString('en-US')} KM`
                        : ''
                    }`}
                  />
                )
              })}
            </ul>
          )}
        </PageSection>

        <PageSection
          title="To read"
          action={
            reports.length > 1 ? (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={markSeen.isPending}
                onClick={() =>
                  markSeen.mutate({ report_ids: reports.map(({ id }) => id), proposal_ids: [] })
                }
              >
                Mark all as seen
              </Button>
            ) : undefined
          }
        >
          {reportsQuery.isError && (
            <InlineError className="mb-3">
              Could not load reports ({reportsQuery.error.message}).
            </InlineError>
          )}
          {markSeen.isError && (
            <InlineError className="mb-3">
              Could not mark it as seen ({markSeen.error.message}).
            </InlineError>
          )}
          {reportsQuery.isPending ? (
            <Skeleton className="bg-secondary h-28 w-full" />
          ) : hasReading ? (
            <ul className="flex flex-col gap-4">
              {briefing && briefingText && (
                <ReadingNote
                  avatar={<AgentAvatar size={46} />}
                  color="var(--gold)"
                  source="Neuro, today's summary"
                  text={briefingText}
                />
              )}
              {council && (
                <ReadingNote
                  avatar={<AgentAvatar size={46} />}
                  color="var(--gold)"
                  title={council.title}
                  source="New council"
                  text={council.summary}
                  actions={
                    <Button asChild variant="ghost" size="sm">
                      <Link to="/council">Open council</Link>
                    </Button>
                  }
                />
              )}
              {reports.map((report) => {
                const { color, agentName } = look(report.domain)
                return (
                  <ReadingNote
                    key={report.id}
                    avatar={<DomainAvatar domain={report.domain} color={color} size={2.25} />}
                    color={color}
                    title={report.title}
                    source={`${report.agent_name ?? agentName ?? 'Report'}, ${formatDayMonth(report.created_at.slice(0, 10))}`}
                    text={report.summary}
                    actions={
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={markSeen.isPending}
                        aria-label={`Mark ${report.title} as seen`}
                        onClick={() =>
                          markSeen.mutate({ report_ids: [report.id], proposal_ids: [] })
                        }
                      >
                        Seen
                      </Button>
                    }
                  />
                )
              })}
            </ul>
          ) : (
            !reportsQuery.isError && (
              <p className="text-text-muted text-sm">Nothing new to read.</p>
            )
          )}
        </PageSection>
      </div>

      {openProposal && (
        <ProposalModal
          proposal={openProposal}
          onClose={() => setOpenProposal(null)}
          onModify={(proposal) => {
            setOpenProposal(null)
            modifyProposal(proposal)
          }}
        />
      )}
    </PageContainer>
  )
}
