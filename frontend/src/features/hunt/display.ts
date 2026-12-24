import { formatDayMonth } from '@/lib/format'
import type { Hunt, HuntKind, HuntScheduleKind, HuntStatus } from './schemas'

export const KIND_LABELS: Record<HuntKind, string> = {
  job: 'Job',
  freelance: 'Freelance',
  offer: 'Offer',
  deal: 'Deal',
  provider: 'Provider',
  client: 'Clients',
  custom: 'Custom',
}

export const STATUS_LABELS: Record<HuntStatus, string> = {
  active: 'Active',
  paused: 'Paused',
  done: 'Done',
}

export const WEEKDAY_LABELS = [
  'Monday',
  'Tuesday',
  'Wednesday',
  'Thursday',
  'Friday',
  'Saturday',
  'Sunday',
]

export function cadenceLabel(hunt: Hunt): string {
  switch (hunt.schedule_kind) {
    case 'once':
      return 'Once, overnight'
    case 'daily':
      return 'Every day'
    case 'interval':
      return hunt.interval_days === 1 ? 'Every day' : `Every ${hunt.interval_days} days`
    case 'weekly':
      return `Weekly · ${WEEKDAY_LABELS[hunt.weekday ?? 0]}`
    case 'monthly_day':
      return `Monthly · on the ${hunt.month_day}${ordinal(hunt.month_day)}`
  }
}

function ordinal(day: number): string {
  if (day >= 11 && day <= 13) return 'th'
  return { 1: 'st', 2: 'nd', 3: 'rd' }[day % 10] ?? 'th'
}

/** Local calendar day (YYYY-MM-DD) of a timestamp — never slice a UTC
 * ISO string, midnight local is the previous UTC day. */
export function localDay(iso: string): string {
  const date = new Date(iso)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

export function scheduleLine(hunt: Hunt): string {
  return [
    cadenceLabel(hunt),
    hunt.next_due_at && `Next ${formatDayMonth(localDay(hunt.next_due_at))}`,
  ]
    .filter(Boolean)
    .join(' • ')
}

export function priceLine(amount: number | null, currency: string): string {
  if (amount === null) return ''
  const value = amount.toLocaleString('en-US')
  return currency ? `${value} ${currency}` : value
}

export type { HuntScheduleKind }
