import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from '@/lib/api-client'
import {
  exerciseSearchSchema,
  foodEntrySchema,
  paginatedFoodSchema,
  paginatedLogsSchema,
  progressSchema,
  templateSchema,
  templatesSchema,
  workoutLogSchema,
  type ExerciseSearchItem,
  type FoodBody,
  type FoodEntry,
  type LogBody,
  type PaginatedFood,
  type PaginatedLogs,
  type Progress,
  type ProgressMetric,
  type TemplateBody,
  type WorkoutEnvironment,
  type WorkoutLog,
  type WorkoutTemplate,
} from './schemas'

export interface ExerciseSearchParams {
  environment: WorkoutEnvironment
  query: string
  muscle: string
  limit?: number
  offset?: number
}

export function useExercisesQuery({
  environment,
  query,
  muscle,
  limit = 20,
  offset = 0,
}: ExerciseSearchParams) {
  const params = new URLSearchParams({
    environment,
    limit: String(limit),
    offset: String(offset),
  })
  if (query.trim()) params.set('q', query.trim())
  if (muscle) params.set('muscle', muscle)
  return useQuery({
    queryKey: ['body-exercises', environment, query, muscle, limit, offset],
    queryFn: ({ signal }) =>
      apiGet(`/api/body/exercises?${params.toString()}`, exerciseSearchSchema, signal),
    staleTime: 60_000,
  })
}

export function useTemplatesQuery() {
  return useQuery<WorkoutTemplate[]>({
    queryKey: ['body-templates'],
    queryFn: ({ signal }) => apiGet('/api/body/workouts', templatesSchema, signal),
    staleTime: 30_000,
  })
}

function useInvalidateTemplates() {
  const queryClient = useQueryClient()
  return () => void queryClient.invalidateQueries({ queryKey: ['body-templates'] })
}

export function useCreateTemplateMutation() {
  const invalidate = useInvalidateTemplates()
  return useMutation<WorkoutTemplate, Error, TemplateBody>({
    mutationFn: (body) => apiPost('/api/body/workouts', body, templateSchema),
    onSuccess: invalidate,
  })
}

export function useUpdateTemplateMutation() {
  const invalidate = useInvalidateTemplates()
  return useMutation<WorkoutTemplate, Error, { id: string; body: TemplateBody }>({
    mutationFn: ({ id, body }) => apiPut(`/api/body/workouts/${id}`, body, templateSchema),
    onSuccess: invalidate,
  })
}

export function useDeleteTemplateMutation() {
  const invalidate = useInvalidateTemplates()
  return useMutation<void, Error, string>({
    mutationFn: (id) => apiDelete(`/api/body/workouts/${id}`),
    onSuccess: invalidate,
  })
}

export function useWorkoutLogsQuery(limit: number, offset: number, enabled = true) {
  return useQuery<PaginatedLogs>({
    queryKey: ['body-workout-logs', limit, offset],
    queryFn: ({ signal }) =>
      apiGet(`/api/body/workout-logs?limit=${limit}&offset=${offset}`, paginatedLogsSchema, signal),
    staleTime: 30_000,
    enabled,
  })
}

/** Phone history: pages of `limit` accumulate until the server runs out. */
export function useWorkoutLogsInfiniteQuery(limit = 10, enabled = true) {
  return useInfiniteQuery<PaginatedLogs, Error>({
    queryKey: ['body-workout-logs', 'infinite', limit],
    initialPageParam: 0,
    queryFn: ({ signal, pageParam }) =>
      apiGet(
        `/api/body/workout-logs?limit=${limit}&offset=${pageParam}`,
        paginatedLogsSchema,
        signal,
      ),
    getNextPageParam: (lastPage, allPages) => {
      const fetched = allPages.reduce((count, page) => count + page.items.length, 0)
      return fetched < lastPage.total ? fetched : undefined
    },
    staleTime: 30_000,
    enabled,
  })
}

/** A logged workout changes its card (last done), the history and the chart. */
function useInvalidateAfterLog() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['body-templates'] })
    void queryClient.invalidateQueries({ queryKey: ['body-workout-logs'] })
    void queryClient.invalidateQueries({ queryKey: ['body-progress'] })
  }
}

export function useCreateLogMutation(templateId: string | undefined) {
  const invalidate = useInvalidateAfterLog()
  return useMutation<WorkoutLog, Error, LogBody>({
    mutationFn: (body) => apiPost(`/api/body/workouts/${templateId}/logs`, body, workoutLogSchema),
    onSuccess: invalidate,
  })
}

export function useUpdateLogMutation() {
  const invalidate = useInvalidateAfterLog()
  return useMutation<WorkoutLog, Error, { id: string; body: LogBody }>({
    mutationFn: ({ id, body }) => apiPut(`/api/body/workout-logs/${id}`, body, workoutLogSchema),
    onSuccess: invalidate,
  })
}

export function useDeleteLogMutation() {
  const invalidate = useInvalidateAfterLog()
  return useMutation<void, Error, string>({
    mutationFn: (id) => apiDelete(`/api/body/workout-logs/${id}`),
    onSuccess: invalidate,
  })
}

function useInvalidateFood() {
  const queryClient = useQueryClient()
  return (entryId?: string) => {
    void queryClient.invalidateQueries({ queryKey: ['body-food'] })
    if (entryId) {
      void queryClient.invalidateQueries({ queryKey: ['body-food-entry', entryId] })
    }
  }
}

export function useFoodEntriesQuery(limit: number, offset: number, enabled = true) {
  return useQuery<PaginatedFood>({
    queryKey: ['body-food', limit, offset],
    queryFn: ({ signal }) =>
      apiGet(`/api/body/food?limit=${limit}&offset=${offset}`, paginatedFoodSchema, signal),
    staleTime: 30_000,
    enabled,
    // A row that says "Analyzing…" updates by itself.
    refetchInterval: (query) =>
      query.state.data?.items.some((entry) => entry.analysis_status === 'pending') ? 3000 : false,
  })
}

/** Phone food history: pages of `limit` accumulate until the server runs out. */
export function useFoodEntriesInfiniteQuery(limit = 10, enabled = true) {
  return useInfiniteQuery<PaginatedFood, Error>({
    queryKey: ['body-food', 'infinite', limit],
    initialPageParam: 0,
    queryFn: ({ signal, pageParam }) =>
      apiGet(`/api/body/food?limit=${limit}&offset=${pageParam}`, paginatedFoodSchema, signal),
    getNextPageParam: (lastPage, allPages) => {
      const fetched = allPages.reduce((count, page) => count + page.items.length, 0)
      return fetched < lastPage.total ? fetched : undefined
    },
    staleTime: 30_000,
    // A row that says "Analyzing…" updates by itself.
    refetchInterval: (query) =>
      query.state.data?.pages.some((page) =>
        page.items.some((entry) => entry.analysis_status === 'pending'),
      )
        ? 3000
        : false,
    enabled,
  })
}

export function useFoodEntryQuery(
  entryId: string | null,
  enabled: boolean,
  refetchIntervalMs?: number,
) {
  return useQuery<FoodEntry>({
    queryKey: ['body-food-entry', entryId],
    queryFn: ({ signal }) => apiGet(`/api/body/food/${entryId}`, foodEntrySchema, signal),
    enabled: enabled && entryId !== null,
    refetchInterval: refetchIntervalMs,
  })
}

export function useAnalyzeFoodMutation() {
  const invalidate = useInvalidateFood()
  return useMutation<FoodEntry, Error, string>({
    mutationFn: (id) => apiPost(`/api/body/food/${id}/analyze`, {}, foodEntrySchema),
    onSuccess: (entry) => invalidate(entry.id),
  })
}

export function useCreateFoodMutation() {
  const invalidate = useInvalidateFood()
  return useMutation<FoodEntry, Error, FoodBody>({
    mutationFn: (body) => apiPost('/api/body/food', body, foodEntrySchema),
    onSuccess: (entry) => invalidate(entry.id),
  })
}

export function useUpdateFoodMutation() {
  const invalidate = useInvalidateFood()
  return useMutation<FoodEntry, Error, { id: string; body: Partial<FoodBody> }>({
    mutationFn: ({ id, body }) => apiPatch(`/api/body/food/${id}`, body, foodEntrySchema),
    onSuccess: (entry) => invalidate(entry.id),
  })
}

export function useDeleteFoodMutation() {
  const invalidate = useInvalidateFood()
  return useMutation<void, Error, string>({
    mutationFn: (id) => apiDelete(`/api/body/food/${id}`),
    onSuccess: (_data, id) => invalidate(id),
  })
}

export function useProgressQuery(metric: ProgressMetric, weeks: number, exerciseId?: string) {
  const params = new URLSearchParams({ metric, weeks: String(weeks) })
  if (exerciseId) params.set('exercise_id', exerciseId)
  return useQuery<Progress>({
    queryKey: ['body-progress', metric, weeks, exerciseId ?? ''],
    queryFn: ({ signal }) =>
      apiGet(`/api/body/progress?${params.toString()}`, progressSchema, signal),
    staleTime: 30_000,
    // The best set is measured for one exercise; until it is chosen there is
    // nothing to ask for.
    enabled: metric !== 'best_set' || Boolean(exerciseId),
  })
}

export type { ExerciseSearchItem }
