import { z } from 'zod'

export const categorySchema = z.object({
  id: z.string(),
  name: z.string(),
  group: z.string(),
  merchant_keywords: z.array(z.string()),
  is_system: z.boolean(),
  created_at: z.string(),
  updated_at: z.string(),
})
export type FinanceCategory = z.infer<typeof categorySchema>
export const categoriesSchema = z.array(categorySchema)

export const subscriptionSchema = z.object({
  id: z.string(),
  name: z.string(),
  merchant_keywords: z.array(z.string()),
  expected_amount_bam: z.number().nullable(),
  billing_day: z.number().nullable(),
  category_id: z.string().nullable(),
  last_paid_at: z.string().nullable(),
  next_due_date: z.string().nullable(),
  missed_cycles: z.number().default(0),
  is_active: z.boolean(),
  created_at: z.string(),
  updated_at: z.string(),
})
export type Subscription = z.infer<typeof subscriptionSchema>
export const subscriptionsSchema = z.array(subscriptionSchema)

export const transactionTypeSchema = z.enum(['expense', 'income', 'atm_withdrawal'])
export type TransactionType = z.infer<typeof transactionTypeSchema>

export const transactionSchema = z.object({
  id: z.string(),
  type: transactionTypeSchema,
  amount_bam: z.number(),
  original_amount: z.number().nullable(),
  original_currency: z.string(),
  fx_estimated: z.boolean(),
  balance_after_bam: z.number().nullable(),
  merchant: z.string(),
  category_id: z.string().nullable(),
  category_name: z.string().nullable(),
  category_group: z.string().nullable(),
  subscription_id: z.string().nullable(),
  subscription_cycle_id: z.string().nullable(),
  source: z.enum(['sms', 'manual']),
  occurred_at: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
})
export type FinanceTransaction = z.infer<typeof transactionSchema>

export const paginatedTransactionsSchema = z.object({
  items: z.array(transactionSchema),
  total: z.number(),
})
export type PaginatedTransactions = z.infer<typeof paginatedTransactionsSchema>

export const summarySchema = z.object({
  as_of: z.string(),
  current_balance_bam: z.number().nullable(),
  balance_as_of: z.string().nullable(),
  month_income_bam: z.number(),
  month_expenses_bam: z.number(),
  month_atm_bam: z.number(),
  breakdown_by_group: z.record(z.string(), z.number()),
  upcoming_subscriptions: z.array(z.record(z.string(), z.unknown())),
  missed_cycles: z.number(),
  paid_this_month: z.number(),
})
export type FinanceSummary = z.infer<typeof summarySchema>

export const dayPointSchema = z.object({
  date: z.string(),
  expenses: z.number(),
  income: z.number(),
  atm: z.number(),
})
export const dayStatsSchema = z.object({
  group_by: z.literal('day'),
  points: z.array(dayPointSchema),
})
export type DayPoint = z.infer<typeof dayPointSchema>

export const groupPointSchema = z.object({
  label: z.string(),
  value: z.number(),
})
export const groupStatsSchema = z.object({
  group_by: z.enum(['group', 'category']),
  points: z.array(groupPointSchema),
})
export type GroupPoint = z.infer<typeof groupPointSchema>

export interface TransactionBody {
  type: TransactionType
  amount_bam: number
  merchant: string
  occurred_at: string
  category_id?: string | null
  category_name?: string | null
  category_group?: string | null
}

export interface TransactionPatchBody {
  merchant?: string
  amount_bam?: number
  type?: TransactionType
  category_id?: string | null
  occurred_at?: string
}

export interface SubscriptionBody {
  name: string
  expected_amount_bam?: number | null
  billing_day?: number | null
  category_id?: string | null
  merchant_keywords?: string[]
}
