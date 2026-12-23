import { differenceInCalendarDays, parseISO } from 'date-fns'

import type { AgentProposal } from '@/features/briefing/schemas'
import type { Vehicle } from '@/features/car/schemas'
import type { FinanceOverview, Transaction } from '@/features/finances/schemas'
import type { Goal } from '@/features/goals/schemas'
import type { Project } from '@/features/projects/schemas'
import type { ScheduleEvent, ScheduleNote } from '@/features/schedule/schemas'

/* What gets onto the Overview. A row needs a reason: something is late, has
 * a deadline close by, or waits for a decision. Plain numbers stay on their
 * own pages. Pure functions over rows the domain pages already load. */

const GOAL_DAYS = 7
const PROJECT_DAYS = 7
const REGISTRATION_DAYS = 30

interface Base {
  key: string
  /** Days until it is due; negative is late. The primary order of the list. */
  days: number
  /** When the item appeared, newest first within the same deadline. */
  created: number
}

function stamp(iso: string | undefined): number {
  const time = iso ? Date.parse(iso) : Number.NaN
  return Number.isFinite(time) ? time : 0
}

export type ActionItem = Base &
  (
    | { type: 'money'; row: Transaction }
    | { type: 'proposal'; proposal: AgentProposal }
    /** `extension` is the agent's pending offer to move this deadline. */
    | { type: 'goal'; goal: Goal; targetDate: string; extension: AgentProposal | null }
    | { type: 'project'; project: Project; targetDate: string }
    | { type: 'registration'; vehicle: Vehicle; expires: string }
    | { type: 'service'; vehicle: Vehicle; currentKm: number; overdueKm: number }
    | { type: 'note'; note: ScheduleNote; onDate: string }
  )

export interface OverviewData {
  overview?: FinanceOverview
  proposals?: AgentProposal[]
  goals?: Goal[]
  projects?: Project[]
  vehicles?: Vehicle[]
  /** Current odometer per vehicle id. */
  currentKm?: Record<string, number | null | undefined>
  notes?: ScheduleNote[]
}

function daysUntil(isoDate: string, today: Date): number {
  return differenceInCalendarDays(parseISO(isoDate), today)
}

function isOpen(goal: Goal): boolean {
  return goal.status === 'active' || goal.status === 'extended'
}

/** Everything that needs the user: most urgent first, then newest first. */
export function buildActions(data: OverviewData, today: Date): ActionItem[] {
  const proposals = data.proposals ?? []
  const items: ActionItem[] = []

  // The finance agent may already be asking about the same late row.
  const askedRows = new Set(
    proposals
      .filter((proposal) => proposal.payload.topic === 'overdue')
      .map((proposal) => proposal.payload.transaction_id),
  )
  const moneyRows = new Map(
    [...(data.overview?.monthly ?? []), ...(data.overview?.domain_rows ?? [])].map((row) => [
      row.id,
      row,
    ]),
  )
  for (const row of moneyRows.values()) {
    if (row.type === 'savings' || row.status !== 'expected' || askedRows.has(row.id)) continue
    const days = daysUntil(row.at, today)
    if (days < 0)
      items.push({ key: `money:${row.id}`, type: 'money', days, created: stamp(row.at), row })
  }

  // An offer to move a deadline belongs to its goal, not next to it.
  const extensions = new Map(
    proposals
      .filter((proposal) => proposal.kind === 'goal_extend')
      .map((proposal) => [proposal.payload.goal_id, proposal]),
  )
  const mergedProposals = new Set<string>()
  for (const goal of data.goals ?? []) {
    if (!isOpen(goal) || !goal.target_date) continue
    const extension = extensions.get(goal.id) ?? null
    const days = daysUntil(goal.target_date, today)
    if (days > GOAL_DAYS && !extension) continue
    if (extension) mergedProposals.add(extension.id)
    items.push({
      key: `goal:${goal.id}`,
      type: 'goal',
      days,
      created: stamp(goal.created_at),
      goal,
      targetDate: goal.target_date,
      extension,
    })
  }

  for (const project of data.projects ?? []) {
    // A paused project is allowed to be late.
    if (!project.target_date || project.status === 'done' || project.status === 'paused') continue
    const days = daysUntil(project.target_date, today)
    if (days > PROJECT_DAYS) continue
    items.push({
      key: `project:${project.id}`,
      type: 'project',
      days,
      created: 0,
      project,
      targetDate: project.target_date,
    })
  }

  for (const proposal of proposals) {
    if (mergedProposals.has(proposal.id)) continue
    // A question about unpaid money is late by definition; the rest is today's.
    const days = proposal.payload.topic === 'overdue' ? -1 : 0
    items.push({
      key: `proposal:${proposal.id}`,
      type: 'proposal',
      days,
      created: stamp(proposal.created_at),
      proposal,
    })
  }

  for (const vehicle of data.vehicles ?? []) {
    if (vehicle.registration_expires) {
      const days = daysUntil(vehicle.registration_expires, today)
      if (days <= REGISTRATION_DAYS) {
        items.push({
          key: `registration:${vehicle.id}`,
          type: 'registration',
          days,
          created: stamp(vehicle.created_at),
          vehicle,
          expires: vehicle.registration_expires,
        })
      }
    }
    const currentKm = data.currentKm?.[vehicle.id] ?? vehicle.initial_mileage_km
    if (vehicle.next_service_km != null && currentKm != null) {
      const overdueKm = currentKm - vehicle.next_service_km
      if (overdueKm >= 0) {
        items.push({
          key: `service:${vehicle.id}`,
          type: 'service',
          days: 0,
          created: stamp(vehicle.created_at),
          vehicle,
          currentKm,
          overdueKm,
        })
      }
    }
  }

  for (const note of data.notes ?? []) {
    if (note.done || !note.on_date) continue
    const days = daysUntil(note.on_date, today)
    if (days <= 0) {
      items.push({
        key: `note:${note.id}`,
        type: 'note',
        days,
        created: stamp(note.created_at),
        note,
        onDate: note.on_date,
      })
    }
  }

  return items.sort((a, b) => a.days - b.days || b.created - a.created)
}

export interface UpcomingEvent {
  event: ScheduleEvent
  date: Date
  days: number
}

/** Yearly events roll to their next date; 29 Feb is kept on 28 Feb in
 * other years, like the backend does. */
export function nextOccurrence(
  event: Pick<ScheduleEvent, 'event_date' | 'yearly'>,
  today: Date,
): Date {
  const date = parseISO(event.event_date)
  if (!event.yearly) return date
  const inYear = (year: number) => {
    const lastDay = new Date(year, date.getMonth() + 1, 0).getDate()
    return new Date(year, date.getMonth(), Math.min(date.getDate(), lastDay))
  }
  const thisYear = inYear(today.getFullYear())
  return differenceInCalendarDays(thisYear, today) >= 0 ? thisYear : inYear(today.getFullYear() + 1)
}

/** Events whose own reminder window has started, the nearest first. */
export function upcomingEvents(events: ScheduleEvent[], today: Date): UpcomingEvent[] {
  return events
    .map((event) => {
      const date = nextOccurrence(event, today)
      return { event, date, days: differenceInCalendarDays(date, today) }
    })
    .filter(({ event, days }) => days >= 0 && days <= event.remind_before_days)
    .sort((a, b) => a.days - b.days)
}

/** "today", "in 5 days", "12 days late". */
export function dueText(days: number): string {
  if (days === 0) return 'today'
  if (days === 1) return 'tomorrow'
  if (days > 1) return `in ${days} days`
  return days === -1 ? '1 day late' : `${-days} days late`
}
