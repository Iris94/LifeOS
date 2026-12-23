import { z } from 'zod'

export const ENVIRONMENT_LABELS = {
  home: 'Home',
  calisthenics: 'Calisthenics',
  gym: 'Gym',
} as const

export type WorkoutEnvironment = keyof typeof ENVIRONMENT_LABELS

// Personalisation keys picked in the workout editor (same lists as the
// backend literals and the 0003 migration CHECKs).
export const workoutColorSchema = z.enum([
  'gold',
  'red',
  'orange',
  'yellow',
  'green',
  'teal',
  'blue',
  'violet',
  'rose',
  'slate',
  'clay',
  'wine',
  'cobalt',
  'petrol',
  'pine',
  'olive',
])
export type WorkoutColor = z.infer<typeof workoutColorSchema>

export const workoutIconSchema = z.enum([
  'dumbbell',
  'flame',
  'timer',
  'pulse',
  'footprints',
  'bike',
  'zap',
  'target',
  'mountain',
])
export type WorkoutIcon = z.infer<typeof workoutIconSchema>

export const exerciseModeSchema = z.enum(['reps', 'time'])
export type ExerciseMode = z.infer<typeof exerciseModeSchema>

export const exerciseSearchItemSchema = z.object({
  id: z.string(),
  name: z.string(),
  muscle: z.string(),
  muscles: z.array(z.string()),
  equipment: z.string(),
  image_url: z.string().nullable(),
})

export type ExerciseSearchItem = z.infer<typeof exerciseSearchItemSchema>

export const exerciseSearchSchema = z.object({
  items: z.array(exerciseSearchItemSchema),
  total: z.number(),
  muscles: z.array(z.string()),
})

export const plannedExerciseSchema = z.object({
  exercise_id: z.string(),
  name: z.string(),
  mode: exerciseModeSchema,
  sets: z.number().nullable(),
  reps: z.number().nullable(),
  duration_sec: z.number().nullable(),
  weight_kg: z.number().nullable(),
})

export type PlannedExercise = z.infer<typeof plannedExerciseSchema>

export const templateSchema = z.object({
  id: z.string(),
  name: z.string(),
  environment: z.enum(['home', 'calisthenics', 'gym']),
  color_key: workoutColorSchema.nullable().default(null),
  icon_key: workoutIconSchema.nullable().default(null),
  is_timed: z.boolean(),
  duration_sec: z.number().nullable(),
  exercises: z.array(plannedExerciseSchema),
  created_by: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
  last_performed_on: z.string().nullable(),
})

export type WorkoutTemplate = z.infer<typeof templateSchema>

export const templatesSchema = z.array(templateSchema)

export type PlannedExerciseInput = Omit<PlannedExercise, 'name'>

export interface TemplateBody {
  name: string
  environment: WorkoutEnvironment
  color_key: WorkoutColor | null
  icon_key: WorkoutIcon | null
  is_timed: boolean
  duration_sec: number | null
  exercises: PlannedExerciseInput[]
}

export const logSetSchema = z.object({
  reps: z.number().nullable(),
  duration_sec: z.number().nullable(),
  weight_kg: z.number().nullable(),
})

export type LogSet = z.infer<typeof logSetSchema>

export const logExerciseSchema = z.object({
  exercise_id: z.string(),
  name: z.string(),
  mode: exerciseModeSchema,
  sets: z.array(logSetSchema),
})

export type LogExercise = z.infer<typeof logExerciseSchema>

export const workoutLogSchema = z.object({
  id: z.string(),
  template_id: z.string().nullable(),
  workout_name: z.string(),
  environment: z.enum(['home', 'calisthenics', 'gym']),
  color_key: workoutColorSchema.nullable().default(null),
  icon_key: workoutIconSchema.nullable().default(null),
  is_timed: z.boolean(),
  performed_on: z.string(),
  duration_sec: z.number().nullable(),
  exercises: z.array(logExerciseSchema),
  notes: z.string().nullable(),
  created_by: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
})

export type WorkoutLog = z.infer<typeof workoutLogSchema>

export const paginatedLogsSchema = z.object({
  items: z.array(workoutLogSchema),
  total: z.number(),
})

export type PaginatedLogs = z.infer<typeof paginatedLogsSchema>

export interface LogSetInput {
  reps: number | null
  duration_sec: number | null
  weight_kg: number | null
}

export interface LogBody {
  performed_on: string
  duration_sec: number | null
  notes: string | null
  exercises: { exercise_id: string; sets: LogSetInput[] }[]
}

export type ProgressMetric = 'workouts' | 'minutes' | 'reps' | 'best_set'

export const progressPointSchema = z.object({
  week_start: z.string(),
  value: z.number().nullable(),
})

export type ProgressPoint = z.infer<typeof progressPointSchema>

export const progressSchema = z.object({
  metric: z.string(),
  unit: z.string(),
  points: z.array(progressPointSchema),
  comparison: z.object({
    current: z.number(),
    previous: z.number(),
    change_pct: z.number().nullable(),
  }),
  missing_duration: z.number(),
  focus: z
    .object({
      note: z.string(),
      agent: z.string(),
    })
    .nullable(),
})

export type Progress = z.infer<typeof progressSchema>

export const foodAnalysisSchema = z.object({
  summary: z.string(),
  estimate: z.object({
    kcal_min: z.number(),
    kcal_max: z.number(),
    protein_g: z.number(),
    carbs_g: z.number(),
    fat_g: z.number(),
  }),
  observations: z.array(z.string()),
  priority: z.number(),
})

export type FoodAnalysis = z.infer<typeof foodAnalysisSchema>

export const foodEntrySchema = z.object({
  id: z.string(),
  eaten_from: z.string(),
  eaten_to: z.string(),
  raw_text: z.string(),
  analysis_status: z.enum(['none', 'pending', 'done', 'failed']),
  analysis: foodAnalysisSchema.nullable(),
  analysis_error: z.string().nullable(),
  neuro_comment: z.string().nullable(),
  clarification: z
    .object({ agent_slug: z.string(), question: z.string(), title: z.string() })
    .nullable()
    .default(null),
  analysis_started_at: z.string().nullable(),
  created_by: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
})

export type FoodEntry = z.infer<typeof foodEntrySchema>

export const paginatedFoodSchema = z.object({
  items: z.array(foodEntrySchema),
  total: z.number(),
})

export type PaginatedFood = z.infer<typeof paginatedFoodSchema>

export interface FoodBody {
  eaten_from: string
  eaten_to: string
  raw_text: string
}
