import { z } from 'zod'

export const goalStatusSchema = z.enum(['active', 'extended', 'completed', 'failed'])
export type GoalStatus = z.infer<typeof goalStatusSchema>

const moneySchema = z
  .union([z.number(), z.string()])
  .nullable()
  .transform((value) => (value === null ? null : Number(value)))

export const goalSchema = z.object({
  id: z.string(),
  title: z.string(),
  text: z.string(),
  domain: z.string().nullable(),
  extra_domains: z.array(z.string()).default([]),
  clarification: z
    .object({ agent_slug: z.string(), question: z.string(), title: z.string() })
    .nullable()
    .default(null),
  target_date: z.string().nullable(),
  target_amount_bam: moneySchema,
  monthly_saving_bam: moneySchema,
  saved_this_month_bam: moneySchema,
  finance_note: z.string(),
  status: goalStatusSchema,
  created_at: z.string(),
  updated_at: z.string(),
})

export type Goal = z.infer<typeof goalSchema>
export const goalsSchema = z.array(goalSchema)

export interface GoalBody {
  title: string
  text: string
  domain: string | null
  extra_domains: string[]
  target_date: string
  target_amount_bam: number | null
}
