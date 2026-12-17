import { z } from 'zod'

export const briefingSchema = z.object({
  agent: z.string(),
  message: z.string(),
  suggestions: z.array(z.string()),
  generatedAt: z.string(),
  reportIds: z.array(z.string()).default([]),
  proposalIds: z.array(z.string()).default([]),
  unseenCount: z.number().default(0),
})

export const eventsCountSchema = z.object({
  count: z.number(),
})

export const eventsSeenSchema = z.object({
  seen: z.number(),
  count: z.number(),
})

export type Briefing = z.infer<typeof briefingSchema>

export const chatResponseSchema = z.object({
  reply: z.string(),
  agent: z.string(),
})

export type ChatResponse = z.infer<typeof chatResponseSchema>
