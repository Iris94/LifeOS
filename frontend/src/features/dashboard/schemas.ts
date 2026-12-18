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

export const chatSegmentSchema = z.object({
  agent: z.string(),
  kind: z.enum(['question', 'summary', 'answer']),
  text: z.string(),
})

export const chatResponseSchema = z.object({
  reply: z.string(),
  agent: z.string(),
  segments: z.array(chatSegmentSchema).default([]),
  subagent_summary: z.string().nullable().optional(),
  user_message_id: z.string().nullable().optional(),
  assistant_message_id: z.string().nullable().optional(),
})

export const chatMessageSchema = z.object({
  id: z.string(),
  agent_slug: z.string(),
  role: z.enum(['user', 'assistant']),
  text: z.string(),
  subagent_summary: z.string().nullable(),
  created_at: z.string(),
})

export const chatHistorySchema = z.array(chatMessageSchema)
export type ChatHistoryMessage = z.infer<typeof chatMessageSchema>

export type ChatResponse = z.infer<typeof chatResponseSchema>
