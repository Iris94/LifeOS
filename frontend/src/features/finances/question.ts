import { z } from 'zod'

/** What a finance question on the Overview is about (backend:
 * services/finances/questions.py) and the answer each topic takes. */
export const questionSchema = z.discriminatedUnion('topic', [
  z.object({
    topic: z.literal('category'),
    type: z.enum(['income', 'expense']),
    title: z.string(),
    suggestion: z.string(),
  }),
  z.object({
    topic: z.literal('overdue'),
    type: z.enum(['income', 'expense']),
    amount: z.number(),
  }),
  z.object({ topic: z.literal('savings'), amount: z.number() }),
  z.object({
    topic: z.literal('goal_spend'),
    goal_title: z.string(),
    // Questions asked before the payload carried the expense's title.
    title: z.string().default('This expense'),
    amount: z.number(),
  }),
])

export type OverdueChoice = 'paid' | 'owed' | 'skipped'
export type GoalSpendChoice = 'completed' | 'not_yet'
export type FinanceAnswer =
  | { category: string }
  | { choice: OverdueChoice }
  | { amount: number }
  | { choice: GoalSpendChoice }

/** The answer already filled in when the question opens. An unpaid item has
 * none: guessing there would move money. */
export function initialAnswer(payload: unknown): FinanceAnswer | undefined {
  const question = questionSchema.safeParse(payload).data
  // A chat suggestion (Modify with agent) preselects the category.
  const suggested =
    payload !== null && typeof payload === 'object' && 'suggested_answer' in payload
      ? String((payload as { suggested_answer: unknown }).suggested_answer)
      : ''
  if (question?.topic === 'category') {
    return { category: suggested.trim() ? suggested.trim() : question.suggestion }
  }
  if (question?.topic === 'savings') return { amount: question.amount }
  return undefined
}
