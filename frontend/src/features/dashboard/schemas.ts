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
  pending_action_id: z.string().nullable().optional(),
  auto_action_id: z.string().nullable().optional(),
})

export const chatActionSchema = z.object({
  id: z.string(),
  conversation_id: z.string().nullable().default(null),
  agent_slug: z.string(),
  domain: z.string().nullable().default(null),
  kind: z.string(),
  title: z.string(),
  rationale: z.string().default(''),
  payload: z.record(z.string(), z.unknown()).default({}),
  status: z.string(),
  applied_resource_ids: z.array(z.string()).default([]),
  decided_at: z.string().nullable().default(null),
  created_at: z.string(),
})

export type ChatAction = z.infer<typeof chatActionSchema>
export const chatActionsSchema = z.array(chatActionSchema)

export const chatMessageSchema = z.object({
  id: z.string(),
  conversation_id: z.string().nullable().default(null),
  agent_slug: z.string(),
  role: z.enum(['user', 'assistant']),
  text: z.string(),
  subagent_summary: z.string().nullable(),
  created_at: z.string(),
})

export const chatHistorySchema = z.array(chatMessageSchema)
export type ChatHistoryMessage = z.infer<typeof chatMessageSchema>

export const chatConversationSchema = z.object({
  id: z.string().nullable(),
  agent_slug: z.string(),
  started_at: z.string(),
  last_at: z.string(),
  message_count: z.number(),
  preview: z.string(),
})

export const chatConversationsSchema = z.array(chatConversationSchema)
export type ChatConversation = z.infer<typeof chatConversationSchema>

export type ChatResponse = z.infer<typeof chatResponseSchema>

/** One NDJSON phase event from POST /api/chat?stream=true. */
export const chatStreamEventSchema = z.object({
  type: z.enum(['routed', 'subagent_summary', 'delegation_failed', 'progress', 'final', 'error']),
  label: z.string().optional(),
  domain: z.string().optional(),
  agent: z.string().optional(),
  agent_name: z.string().optional(),
  text: z.string().optional(),
  task: z.string().optional(),
  action_applied: z.boolean().optional(),
  actions_applied: z.number().optional(),
  detail: z.string().optional(),
  response: chatResponseSchema.optional(),
})

export type ChatStreamEvent = z.infer<typeof chatStreamEventSchema>
