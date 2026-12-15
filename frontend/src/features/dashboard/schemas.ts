import { z } from 'zod'

export const timelineItemSchema = z.object({
  time: z.string(),
  title: z.string(),
  status: z.enum(['done', 'current', 'upcoming']),
  meta: z.string().optional(),
})

export const dashboardSummarySchema = z.object({
  finance: z.object({
    balance: z.number(),
    currency: z.string(),
    monthIn: z.number(),
    monthOut: z.number(),
    trend30d: z.array(z.number()),
    goal: z.object({
      name: z.string(),
      current: z.number(),
      target: z.number(),
      deadline: z.string(),
    }),
  }),
  health: z.object({
    steps: z.object({
      value: z.number(),
      goal: z.number(),
    }),
    weight: z.object({
      value: z.number(),
      unit: z.string(),
      deltaWeek: z.number(),
    }),
    nextWorkout: z.object({
      title: z.string(),
      durationMin: z.number(),
      at: z.string(),
    }),
  }),
  car: z.object({
    nextServiceKm: z.number(),
    registrationDue: z.string(),
    fuelThisMonth: z.number(),
  }),
  jobs: z.object({
    newLeads: z.number(),
    draftsReady: z.number(),
    topScore: z.number(),
  }),
  today: z.array(timelineItemSchema),
})

export type DashboardSummary = z.infer<typeof dashboardSummarySchema>
export type TimelineItemData = z.infer<typeof timelineItemSchema>

export const briefingSchema = z.object({
  agent: z.string(),
  message: z.string(),
  suggestions: z.array(z.string()),
  generatedAt: z.string(),
})

export type Briefing = z.infer<typeof briefingSchema>

export const transactionSchema = z.object({
  id: z.string(),
  date: z.string(),
  merchant: z.string(),
  category: z.string(),
  amount: z.number(),
  source: z.string(),
})

export const transactionsSchema = z.array(transactionSchema)

export type Transaction = z.infer<typeof transactionSchema>

export const chatRequestSchema = z.object({
  message: z.string(),
})

export const chatResponseSchema = z.object({
  reply: z.string(),
  agent: z.string(),
})

export type ChatResponse = z.infer<typeof chatResponseSchema>
