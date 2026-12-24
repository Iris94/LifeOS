import { z } from 'zod'

const moneySchema = z.union([z.number(), z.string()]).transform(Number)

export const huntKindSchema = z.enum([
  'job',
  'freelance',
  'offer',
  'deal',
  'provider',
  'client',
  'custom',
])
export type HuntKind = z.infer<typeof huntKindSchema>

export const huntStatusSchema = z.enum(['active', 'paused', 'done'])
export type HuntStatus = z.infer<typeof huntStatusSchema>

export const huntScheduleKindSchema = z.enum(['once', 'daily', 'interval', 'weekly', 'monthly_day'])
export type HuntScheduleKind = z.infer<typeof huntScheduleKindSchema>

export const huntSchema = z.object({
  id: z.string(),
  title: z.string(),
  description: z.string(),
  kind: huntKindSchema,
  status: huntStatusSchema,
  keywords: z.array(z.string()),
  include_domains: z.array(z.string()),
  exclude_terms: z.array(z.string()),
  geography: z.string(),
  price_min: moneySchema.nullable(),
  price_max: moneySchema.nullable(),
  price_currency: z.string(),
  max_age_days: z.number(),
  want_contacts: z.boolean(),
  schedule_kind: huntScheduleKindSchema,
  interval_days: z.number(),
  weekday: z.number().nullable(),
  month_day: z.number(),
  next_due_at: z.string().nullable(),
  last_run_at: z.string().nullable(),
  last_run_note: z.string(),
  last_run_failed: z.boolean(),
  progress_md: z.string(),
  goal_id: z.string().nullable(),
  new_count: z.number().default(0),
  waiting_question_id: z.string().nullable().default(null),
  created_at: z.string(),
  updated_at: z.string(),
})
export type Hunt = z.infer<typeof huntSchema>
export const huntsSchema = z.array(huntSchema)

export const huntEntryStatusSchema = z.enum(['new', 'seen', 'starred', 'dismissed', 'archived'])
export type HuntEntryStatus = z.infer<typeof huntEntryStatusSchema>

export const huntEntrySchema = z.object({
  id: z.string(),
  hunt_id: z.string(),
  kind: z.string(),
  title: z.string(),
  org: z.string(),
  url: z.string(),
  source_domain: z.string(),
  provider: z.string(),
  published_at: z.string().nullable(),
  snippet: z.string(),
  price_amount: moneySchema.nullable(),
  price_currency: z.string(),
  contact_name: z.string(),
  contact_title: z.string(),
  contact_email: z.string(),
  contact_phone: z.string(),
  contact_url: z.string(),
  first_seen_at: z.string(),
  last_seen_at: z.string(),
  seen_count: z.number(),
  status: huntEntryStatusSchema,
  created_at: z.string(),
  updated_at: z.string(),
})
export type HuntEntry = z.infer<typeof huntEntrySchema>
export const huntEntriesSchema = z.array(huntEntrySchema)

export interface HuntBody {
  title: string
  description: string
  kind: HuntKind
  status: HuntStatus
  keywords: string[]
  include_domains: string[]
  exclude_terms: string[]
  geography: string
  price_min: number | null
  price_max: number | null
  price_currency: string
  max_age_days: number
  want_contacts: boolean
  schedule_kind: HuntScheduleKind
  interval_days: number
  weekday: number | null
  month_day: number
  goal_id: string | null
}
