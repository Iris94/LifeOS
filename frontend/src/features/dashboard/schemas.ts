import { z } from 'zod'

export const briefingSchema = z.object({
  agent: z.string(),
  message: z.string(),
  suggestions: z.array(z.string()),
  generatedAt: z.string(),
})

export type Briefing = z.infer<typeof briefingSchema>

export const chatResponseSchema = z.object({
  reply: z.string(),
  agent: z.string(),
})

export type ChatResponse = z.infer<typeof chatResponseSchema>
