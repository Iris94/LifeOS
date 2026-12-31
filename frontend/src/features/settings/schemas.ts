import { z } from 'zod'

import { AGENT_COLOR_KEYS } from '@/components/agent/agentAppearance'

export const providerSchema = z.object({
  id: z.string(),
  name: z.string(),
  base_url: z.string(),
  default_model: z.string(),
  is_active: z.boolean(),
  created_at: z.string(),
  updated_at: z.string(),
  tokens_30d_in: z.number().default(0),
  tokens_30d_out: z.number().default(0),
  runs_30d: z.number().default(0),
})

export const providerBalanceSchema = z.object({
  supported: z.boolean(),
  balances: z.array(
    z.object({
      currency: z.string(),
      total_balance: z.string(),
      granted_balance: z.string(),
      topped_up_balance: z.string(),
    }),
  ),
  error: z.string().nullable(),
})

export type ProviderBalance = z.infer<typeof providerBalanceSchema>

export type Provider = z.infer<typeof providerSchema>

export const providersSchema = z.array(providerSchema)

export const createProviderBodySchema = z.object({
  name: z.string().min(1),
  base_url: z.string().min(1),
  api_key: z.string().min(1),
  default_model: z.string().min(1),
  is_active: z.boolean().default(true),
})

export type CreateProviderBody = z.infer<typeof createProviderBodySchema>

export const updateProviderBodySchema = z.object({
  name: z.string().min(1).optional(),
  base_url: z.string().min(1).optional(),
  api_key: z.string().min(1).optional(),
  default_model: z.string().min(1).optional(),
  is_active: z.boolean().optional(),
})

export type UpdateProviderBody = z.infer<typeof updateProviderBodySchema>

export const testConnectionSchema = z.object({
  ok: z.boolean(),
  provider_id: z.string(),
  model: z.string(),
  latency_ms: z.number().nullable(),
  error: z.string().nullable(),
})

export type TestConnectionResult = z.infer<typeof testConnectionSchema>

export const agentSchema = z.object({
  id: z.string(),
  slug: z.string(),
  name: z.string(),
  role: z.string(),
  domain: z.string().nullable(),
  instructions: z.string().nullable(),
  md_spec_path: z.string().nullable(),
  provider_id: z.string().nullable(),
  model_override: z.string().nullable(),
  color_key: z.enum(AGENT_COLOR_KEYS).nullable(),
  allowed_tools: z.array(z.string()),
  cron_schedule: z.string().nullable(),
  is_active: z.boolean(),
  created_at: z.string(),
  updated_at: z.string(),
})

export type Agent = z.infer<typeof agentSchema>

export const agentsSchema = z.array(agentSchema)

export const domainSchema = z.object({
  key: z.string(),
  label: z.string(),
})

export type DomainOption = z.infer<typeof domainSchema>

export const domainsSchema = z.array(domainSchema)

export const createAgentBodySchema = z.object({
  name: z.string().min(1),
  domain: z.string().min(1),
  instructions: z.string().min(1).max(20000),
  provider_id: z.string().nullable().optional(),
  model_override: z.string().nullable().optional(),
  color_key: z.enum(AGENT_COLOR_KEYS).nullable().optional(),
})

export type CreateAgentBody = z.infer<typeof createAgentBodySchema>

export const updateAgentBodySchema = z.object({
  name: z.string().min(1).optional(),
  domain: z.string().min(1).nullable().optional(),
  instructions: z.string().min(1).max(20000).optional(),
  provider_id: z.string().nullable().optional(),
  model_override: z.string().nullable().optional(),
  color_key: z.enum(AGENT_COLOR_KEYS).nullable().optional(),
  is_active: z.boolean().optional(),
})

export type UpdateAgentBody = z.infer<typeof updateAgentBodySchema>

export const importConversationBodySchema = z.object({
  text: z.string().min(1).max(120000),
  source: z.string().max(200).default(''),
})

export type ImportConversationBody = z.infer<typeof importConversationBodySchema>

export const importConversationResultSchema = z.object({
  items: z.number(),
  proposals_created: z.number(),
  memory_notes: z.number(),
  dropped: z.number(),
})

export type ImportConversationResult = z.infer<typeof importConversationResultSchema>
