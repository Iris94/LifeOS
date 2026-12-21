import { z } from 'zod'

const moneySchema = z
  .union([z.number(), z.string()])
  .nullable()
  .transform((value) => (value === null ? null : Number(value)))

export const scheduleEventSchema = z.object({
  id: z.string(),
  title: z.string(),
  event_date: z.string(),
  kind: z.enum(['event', 'birthday', 'deadline', 'appointment', 'reminder']),
  yearly: z.boolean(),
  remind_before_days: z.number(),
  notes: z.string(),
  domain: z.string().nullable(),
  extra_domains: z.array(z.string()).default([]),
  clarification: z
    .object({ agent_slug: z.string(), question: z.string(), title: z.string() })
    .nullable()
    .default(null),
  amount_bam: moneySchema,
  created_at: z.string(),
  updated_at: z.string(),
})

export type ScheduleEvent = z.infer<typeof scheduleEventSchema>
export const scheduleEventsSchema = z.array(scheduleEventSchema)

export type ScheduleEventKind = ScheduleEvent['kind']

export interface ScheduleEventBody {
  title: string
  event_date: string
  kind: ScheduleEventKind
  yearly: boolean
  remind_before_days: number
  notes: string
  domain: string | null
  extra_domains: string[]
  amount_bam: number | null
}

export const scheduleNoteSchema = z.object({
  id: z.string(),
  text: z.string(),
  on_date: z.string().nullable(),
  done: z.boolean(),
  created_at: z.string(),
  updated_at: z.string(),
})

export type ScheduleNote = z.infer<typeof scheduleNoteSchema>
export const scheduleNotesSchema = z.array(scheduleNoteSchema)
