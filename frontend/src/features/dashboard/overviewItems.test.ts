import { describe, expect, it } from 'vitest'

import type { AgentProposal } from '@/features/briefing/schemas'
import type { Vehicle } from '@/features/car/schemas'
import type { FinanceOverview } from '@/features/finances/schemas'
import type { Goal } from '@/features/goals/schemas'
import type { ScheduleEvent, ScheduleNote } from '@/features/schedule/schemas'
import { buildActions, dueText, nextOccurrence, upcomingEvents } from './overviewItems'

const TODAY = new Date(2026, 11, 22, 9)

const bill = { id: 't1', type: 'expense', status: 'expected', at: '2026-12-10T09:00' }
const overview = (monthly: unknown[], domain_rows: unknown[] = []) =>
  ({ monthly, domain_rows }) as unknown as FinanceOverview
const proposal = (id: string, kind: string, payload: object = {}, created_at = '') =>
  ({ id, kind, payload, created_at }) as unknown as AgentProposal
const goal = (id: string, target_date: string | null, status = 'active') =>
  ({ id, target_date, status }) as Goal
const vehicle = (patch: Partial<Vehicle>) =>
  ({
    id: 'v1',
    registration_expires: null,
    next_service_km: null,
    initial_mileage_km: 1000,
    ...patch,
  }) as Vehicle

const keys = (data: Parameters<typeof buildActions>[0]) =>
  buildActions(data, TODAY).map((item) => item.key)

describe('buildActions', () => {
  it('takes only unpaid money whose date has passed, once per row', () => {
    const rows = [
      bill,
      { ...bill, id: 't2', at: '2026-12-22T18:00' },
      { ...bill, id: 't3', status: 'completed' },
      { ...bill, id: 't4', type: 'savings' },
    ]
    expect(keys({ overview: overview(rows, [bill]) })).toEqual(['money:t1'])
  })

  it('does not repeat a late row the finance agent already asks about', () => {
    const question = proposal('p1', 'finance_question', { topic: 'overdue', transaction_id: 't1' })
    expect(keys({ overview: overview([bill]), proposals: [question] })).toEqual(['proposal:p1'])
  })

  it('folds an offer to move a deadline into its goal', () => {
    const extension = proposal('p1', 'goal_extend', { goal_id: 'g1' })
    const [item, ...rest] = buildActions(
      { goals: [goal('g1', '2026-12-20')], proposals: [extension] },
      TODAY,
    )
    expect(rest).toEqual([])
    expect(item).toMatchObject({ key: 'goal:g1', days: -2, extension: { id: 'p1' } })
  })

  it('leaves out goals that are far away, undated or finished', () => {
    const goals = [
      goal('near', '2026-12-29'),
      goal('far', '2026-12-30'),
      goal('undated', null),
      goal('done', '2026-12-01', 'completed'),
    ]
    expect(keys({ goals })).toEqual(['goal:near'])
  })

  it('warns about registration 30 days ahead and service once it is due', () => {
    const car = vehicle({ registration_expires: '2027-01-21', next_service_km: 1500 })
    expect(keys({ vehicles: [car], currentKm: { v1: 1499 } })).toEqual(['registration:v1'])
    expect(keys({ vehicles: [car], currentKm: { v1: 1500 } })).toEqual([
      'service:v1',
      'registration:v1',
    ])
    expect(keys({ vehicles: [vehicle({ registration_expires: '2027-01-22' })] })).toEqual([])
  })

  it('puts the latest first and future deadlines last', () => {
    const notes = [
      { id: 'n1', done: false, on_date: '2026-12-22' },
      { id: 'n2', done: false, on_date: '2026-12-23' },
      { id: 'n3', done: true, on_date: '2026-12-01' },
    ] as ScheduleNote[]
    const older = proposal('p-old', 'question', {}, '2026-12-20T09:00:00Z')
    const newer = proposal('p-new', 'project_document', {}, '2026-12-22T09:00:00Z')
    expect(
      keys({
        overview: overview([bill]),
        goals: [goal('g1', '2026-12-25')],
        notes,
        proposals: [older, newer],
      }),
    ).toEqual(['money:t1', 'proposal:p-new', 'proposal:p-old', 'note:n1', 'goal:g1'])
  })
})

describe('upcomingEvents', () => {
  it('shows an event only from its own reminder day on', () => {
    const event = (id: string, event_date: string, remind_before_days: number, yearly = false) =>
      ({ id, event_date, remind_before_days, yearly }) as ScheduleEvent
    const events = [
      event('later', '2026-12-30', 3),
      event('birthday', '1990-12-25', 3, true),
      event('today', '2026-12-22', 0),
      event('past', '2026-12-21', 5),
    ]
    expect(upcomingEvents(events, TODAY).map(({ event: { id } }) => id)).toEqual([
      'today',
      'birthday',
    ])
  })

  it('keeps 29 February on the 28th in other years', () => {
    const date = nextOccurrence({ event_date: '2000-02-29', yearly: true }, TODAY)
    expect([date.getFullYear(), date.getMonth(), date.getDate()]).toEqual([2027, 1, 28])
  })
})

describe('dueText', () => {
  it('reads naturally around today', () => {
    expect([-12, -1, 0, 1, 5].map(dueText)).toEqual([
      '12 days late',
      '1 day late',
      'today',
      'tomorrow',
      'in 5 days',
    ])
  })
})
