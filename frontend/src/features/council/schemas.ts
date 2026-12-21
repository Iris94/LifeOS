import { z } from 'zod'

export const councilMessageSchema = z.object({
  round: z.number(),
  kind: z.enum(['opening', 'statement', 'interjection', 'response', 'closing']),
  agent_slug: z.string(),
  agent_name: z.string(),
  domain: z.string().nullable().default(null),
  text: z.string(),
  text_bs: z.string().nullable().default(null),
})
export type CouncilMessage = z.infer<typeof councilMessageSchema>

export const councilSchema = z.object({
  id: z.string(),
  title: z.string(),
  title_bs: z.string().default(''),
  summary: z.string(),
  summary_bs: z.string().default(''),
  created_at: z.string(),
  viewed_at: z.string().nullable().default(null),
  messages: z.array(councilMessageSchema).default([]),
})
export type Council = z.infer<typeof councilSchema>
