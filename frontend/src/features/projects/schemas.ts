import { z } from 'zod'

import { PALETTE_KEYS, type PaletteKey } from '@/components/widgets/palette'

const moneySchema = z.union([z.number(), z.string()]).transform(Number)

export const projectStatusSchema = z.enum(['idea', 'shaping', 'active', 'paused', 'done'])
export type ProjectStatus = z.infer<typeof projectStatusSchema>

export const projectSchema = z.object({
  id: z.string(),
  title: z.string(),
  description: z.string(),
  /** "Where it stands": the agent keeps it, the user may correct it. */
  progress_md: z.string(),
  progress_previous_md: z.string(),
  progress_updated_at: z.string().nullable(),
  status: projectStatusSchema,
  color_key: z.enum(PALETTE_KEYS).nullable(),
  target_date: z.string().nullable(),
  budget_bam: moneySchema.nullable(),
  spent_bam: moneySchema,
  goal_id: z.string().nullable(),
  extra_domains: z.array(z.string()),
  repo_full_name: z.string().nullable(),
  repo_branch: z.string(),
  nightly_enabled: z.boolean(),
  last_checked_at: z.string().nullable(),
  working: z.boolean(),
  /** How the agent's last run ended. */
  work_note: z.string(),
  work_failed: z.boolean(),
  latest_version: z.number().nullable(),
  waiting_document_id: z.string().nullable(),
  items: z.array(
    z.object({
      id: z.string(),
      text: z.string(),
      done_when: z.string(),
      status: z.string(),
      note: z.string(),
    }),
  ),
})
export type Project = z.infer<typeof projectSchema>
export const projectsSchema = z.array(projectSchema)

export interface ProjectBody {
  title: string
  description: string
  progress_md: string
  status: ProjectStatus
  color_key: PaletteKey | null
  target_date: string | null
  budget_bam: number | null
  goal_id: string | null
  extra_domains: string[]
  repo_full_name: string | null
  repo_branch: string
  nightly_enabled: boolean
}

export const projectDocumentSchema = z.object({
  id: z.string(),
  project_id: z.string(),
  version: z.number().nullable(),
  title: z.string(),
  mode: z.string(),
  status: z.enum(['draft', 'pending', 'published', 'rejected']),
  content_md: z.string(),
  /** The answer to a version of a project without a repository. */
  response_md: z.string().default(''),
  /** Its file in the repository; null when the text is kept here. */
  path: z.string().nullable(),
  created_at: z.string(),
})
export type ProjectDocument = z.infer<typeof projectDocumentSchema>
export const projectDocumentsSchema = z.array(projectDocumentSchema)

export const repositorySchema = z.object({
  full_name: z.string(),
  default_branch: z.string(),
  private: z.boolean(),
  description: z.string(),
  language: z.string().nullable(),
  pushed_at: z.string().nullable(),
})
export type Repository = z.infer<typeof repositorySchema>
export const repositoriesSchema = z.array(repositorySchema)
