import { z } from 'zod'

export const plannedExerciseSchema = z.object({
  exercise_id: z.string(),
  name: z.string().optional(),
  mode: z.enum(['reps', 'time']),
  sets: z.number().nullable(),
  reps: z.number().nullable(),
  duration_sec: z.number().nullable(),
  weight_kg: z.number().nullable(),
})

export type PlannedExercise = z.infer<typeof plannedExerciseSchema>

export const templatePayloadSchema = z.object({
  name: z.string(),
  environment: z.string(),
  color_key: z.string().nullable(),
  icon_key: z.string().nullable(),
  is_timed: z.boolean(),
  duration_sec: z.number().nullable(),
  exercises: z.array(plannedExerciseSchema),
})

export type TemplatePayload = z.infer<typeof templatePayloadSchema>

export const proposalSchema = z.object({
  id: z.string(),
  domain: z.string(),
  agent_id: z.string().nullable(),
  run_id: z.string().nullable(),
  report_id: z.string().nullable(),
  kind: z.enum([
    'workout_create',
    'workout_update',
    'question',
    'finance_question',
    'playbook_amendment',
    'goal_create',
    'goal_extend',
    'goal_complete',
    'project_document',
    'project_question',
    'hunt_outreach',
    'hunt_question',
    'schedule_event_create',
    'memory_import',
  ]),
  title: z.string(),
  rationale: z.string(),
  payload: z.record(z.string(), z.unknown()),
  base_template_id: z.string().nullable(),
  base_snapshot: z.record(z.string(), z.unknown()).nullable(),
  status: z.enum(['pending', 'accepted', 'rejected', 'applied']),
  decided_at: z.string().nullable(),
  applied_resource_id: z.string().nullable(),
  presented_at: z.string().nullable(),
  user_seen_at: z.string().nullable().default(null),
  created_at: z.string(),
  updated_at: z.string(),
})

export type AgentProposal = z.infer<typeof proposalSchema>
export const proposalsSchema = z.array(proposalSchema)

export const documentSchema = z.object({
  id: z.string(),
  domain: z.string(),
  title: z.string(),
  content_md: z.string(),
  version: z.number(),
  watermark_run_id: z.string().nullable(),
  watermark_at: z.string().nullable(),
  generated_by_agent_id: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
})

export type DomainDocument = z.infer<typeof documentSchema>
export const documentsSchema = z.array(documentSchema)

export const reportSchema = z.object({
  id: z.string(),
  domain: z.string(),
  agent_id: z.string().nullable(),
  agent_name: z.string().nullable(),
  run_id: z.string().nullable(),
  title: z.string(),
  summary: z.string(),
  priority: z.number(),
  payload: z.record(z.string(), z.unknown()),
  read_by_neuro_at: z.string().nullable(),
  user_seen_at: z.string().nullable().default(null),
  created_at: z.string(),
})

export type AgentReport = z.infer<typeof reportSchema>
export const reportsSchema = z.array(reportSchema)

export const jobDefinitionSchema = z.object({
  key: z.string(),
  domain: z.string(),
  cadence: z.string(),
  weekday: z.number().nullable(),
  description: z.string(),
})

export type JobDefinition = z.infer<typeof jobDefinitionSchema>
export const jobDefinitionsSchema = z.array(jobDefinitionSchema)

export const jobRunSchema = z.object({
  id: z.string(),
  job_key: z.string(),
  domain: z.string(),
  cadence: z.string(),
  period_start: z.string(),
  period_end: z.string(),
  trigger: z.string(),
  status: z.string(),
  agent_run_id: z.string().nullable(),
  output: z.record(z.string(), z.unknown()),
  error: z.string().nullable(),
  started_at: z.string().nullable(),
  finished_at: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
})

export type JobRun = z.infer<typeof jobRunSchema>

export interface JobRunBody {
  domain: string
  cadence: string
  as_of?: string
  force?: boolean
}
