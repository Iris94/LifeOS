import { z } from 'zod'

export const categorySchema = z.object({
  id: z.string(),
  type: z.enum(['income', 'expense']),
  name: z.string(),
})
export const categoriesSchema = z.array(categorySchema)

export const transactionSchema = z.object({
  id: z.string(),
  type: z.enum(['income', 'expense', 'savings']),
  kind: z.enum(['subscription', 'recurring', 'planned']).nullable(),
  status: z.enum(['expected', 'completed', 'skipped']),
  title: z.string(),
  notes: z.string(),
  amount: z.number(),
  /** Local time, YYYY-MM-DDTHH:mm. */
  at: z.string(),
  category_id: z.string().nullable(),
  /** The category's name, "Other" while the transaction is unsorted. */
  category: z.string(),
  monthly_id: z.string().nullable(),
  /** The month a monthly row belongs to, even when paid in a later one. */
  period_month: z.string().nullable(),
  /** Originating domain for rows typed in another domain's finance form. */
  domain: z.string().nullable().default(null),
  /** Additional visibility domains (multi-pick); primary above owns counting. */
  extra_domains: z.array(z.string()).default([]),
  /** The project the money was for. */
  project_id: z.string().nullable().default(null),
  /** Set on the savings row that carries what was left of this month. */
  closes_month: z.string().nullable(),
  /** The repeating item behind it is still active. */
  repeats: z.boolean(),
  /** How often that item repeats; null for one-off rows. */
  cadence: z.enum(['monthly', 'yearly']).nullable().default(null),
  source: z.enum(['manual', 'sms', 'system']),
  clarification: z
    .object({ agent_slug: z.string(), question: z.string(), title: z.string() })
    .nullable()
    .default(null),
})
export type Transaction = z.infer<typeof transactionSchema>
export const transactionsSchema = z.array(transactionSchema)
export type TransactionType = Transaction['type']
export type TransactionStatus = Transaction['status']
export type MonthlyKind = 'subscription' | 'recurring'
export type Cadence = NonNullable<Transaction['cadence']>

export const paginatedTransactionsSchema = z.object({
  items: z.array(transactionSchema),
  total: z.number(),
})

const categoryTotalSchema = z.object({
  category: z.string(),
  amount: z.number(),
})
export type CategoryTotal = z.infer<typeof categoryTotalSchema>

const yearlyItemSchema = z.object({
  id: z.string(),
  type: z.enum(['income', 'expense']),
  kind: z.enum(['subscription', 'recurring']),
  title: z.string(),
  amount: z.number(),
  /** YYYY-MM-DD */
  next_due: z.string(),
})
export type YearlyItem = z.infer<typeof yearlyItemSchema>

export const overviewSchema = z.object({
  /** The current month, YYYY-MM. */
  month: z.string(),
  facts: z.object({
    received: z.number(),
    expected_income: z.number(),
    spent: z.number(),
    reserved: z.number(),
    set_aside: z.number(),
    /** Can be negative while the salary is still expected. */
    available: z.number(),
    in_hand: z.number(),
  }),
  /** One-off transactions only; the monthly ones are in `monthly`. */
  income: z.array(categoryTotalSchema),
  expenses: z.array(categoryTotalSchema),
  savings_total: z.number(),
  savings_planned: z.array(transactionSchema),
  /** This month's rows of repeating items (monthly and yearly, see their
   * cadence), plus unpaid ones of earlier months. */
  monthly: z.array(transactionSchema),
  /** Everything that repeats once a year, the nearest first. */
  yearly: z.array(yearlyItemSchema).default([]),
  /** Rows tagged with an origin domain; grouped separately in the charts. */
  domain_rows: z.array(transactionSchema).default([]),
})

export type LinkableDomain = 'body' | 'goals' | 'car' | 'schedule' | 'projects'

export interface DomainEntryBody {
  domain: LinkableDomain
  type: 'income' | 'expense' | 'savings'
  title: string
  amount: number
  kind: 'subscription' | 'recurring' | 'planned'
  on_date: string
  notes: string
}
export type FinanceOverview = z.infer<typeof overviewSchema>

export const cashFlowSchema = z.array(
  z.object({ date: z.string(), income: z.number(), expense: z.number() }),
)
export type FlowPoint = z.infer<typeof cashFlowSchema>[number]

export interface TransactionBody {
  type: 'income' | 'expense'
  title: string
  amount: number
  at: string
  notes: string
  domain?: LinkableDomain | null
  extra_domains?: LinkableDomain[]
  project_id?: string | null
}
/** Only what changed; a null category means Other, a null domain clears the tag. */
export type TransactionPatchBody = Partial<TransactionBody> & { category_id?: string | null }
