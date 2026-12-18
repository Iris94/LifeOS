import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api-client'
import { goalSchema, goalsSchema, type Goal, type GoalBody, type GoalStatus } from './schemas'

export const GOALS_KEY = 'goals'

export function useGoalsQuery() {
  return useQuery<Goal[]>({
    queryKey: [GOALS_KEY],
    queryFn: ({ signal }) => apiGet('/api/goals', goalsSchema, signal),
    staleTime: 30_000,
  })
}

function useInvalidateGoals() {
  const queryClient = useQueryClient()
  return () => void queryClient.invalidateQueries({ queryKey: [GOALS_KEY] })
}

export function useCreateGoalMutation() {
  const invalidate = useInvalidateGoals()
  return useMutation<Goal, Error, GoalBody>({
    mutationFn: (body) => apiPost('/api/goals', body, goalSchema),
    onSuccess: invalidate,
  })
}

export function useUpdateGoalMutation() {
  const invalidate = useInvalidateGoals()
  return useMutation<Goal, Error, { id: string; body: Partial<GoalBody> }>({
    mutationFn: ({ id, body }) => apiPatch(`/api/goals/${id}`, body, goalSchema),
    onSuccess: invalidate,
  })
}

export function useSetGoalStatusMutation() {
  const invalidate = useInvalidateGoals()
  return useMutation<
    Goal,
    Error,
    { id: string; status: GoalStatus; target_date?: string | null }
  >({
    mutationFn: ({ id, ...body }) => apiPatch(`/api/goals/${id}/status`, body, goalSchema),
    onSuccess: invalidate,
  })
}

export function useDeleteGoalMutation() {
  const invalidate = useInvalidateGoals()
  return useMutation<void, Error, string>({
    mutationFn: (id) => apiDelete(`/api/goals/${id}`),
    onSuccess: invalidate,
  })
}
