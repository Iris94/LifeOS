import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FINANCES_KEY } from '@/features/finances/api'
import { GOALS_KEY } from '@/features/goals/api'
import { EVENTS_KEY } from '@/features/schedule/api'
import { PROJECTS_KEY } from '@/features/projects/api'
import type { FinanceAnswer } from '@/features/finances/question'
import { apiGet, apiPost } from '@/lib/api-client'
import {
  documentsSchema,
  jobDefinitionsSchema,
  jobRunSchema,
  proposalSchema,
  proposalsSchema,
  reportsSchema,
  type JobRunBody,
} from './schemas'

/** What a question asks for: a finance choice, or a sentence. */
export type ProposalAnswer = FinanceAnswer | { text: string }

export function useProposalsQuery(status: string | undefined = 'pending') {
  const params = new URLSearchParams()
  if (status) params.set('status', status)
  const query = params.toString()
  return useQuery({
    queryKey: ['briefing-proposals', status ?? ''],
    queryFn: ({ signal }) =>
      apiGet(`/api/proposals${query ? `?${query}` : ''}`, proposalsSchema, signal),
    staleTime: 15_000,
    // Scheduler-created proposals appear without a manual refresh.
    refetchInterval: 30_000,
  })
}

function useInvalidateForge() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['briefing-proposals'] })
    void queryClient.invalidateQueries({ queryKey: ['briefing-documents'] })
    void queryClient.invalidateQueries({ queryKey: ['briefing-reports'] })
    void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    void queryClient.invalidateQueries({ queryKey: [FINANCES_KEY] })
    // An accepted proposal can change a goal, an event or a workout.
    void queryClient.invalidateQueries({ queryKey: [GOALS_KEY] })
    void queryClient.invalidateQueries({ queryKey: [EVENTS_KEY] })
    void queryClient.invalidateQueries({ queryKey: ['body-templates'] })
    void queryClient.invalidateQueries({ queryKey: [PROJECTS_KEY] })
  }
}

export function useAcceptProposalMutation() {
  const invalidate = useInvalidateForge()
  return useMutation({
    mutationFn: ({ id, answer }: { id: string; answer?: ProposalAnswer }) =>
      apiPost(`/api/proposals/${id}/accept`, { answer: answer ?? null }, proposalSchema),
    onSuccess: invalidate,
  })
}

export function useRejectProposalMutation() {
  const invalidate = useInvalidateForge()
  return useMutation({
    mutationFn: (id: string) => apiPost(`/api/proposals/${id}/reject`, {}, proposalSchema),
    onSuccess: invalidate,
  })
}

export function useDocumentsQuery() {
  return useQuery({
    queryKey: ['briefing-documents'],
    queryFn: ({ signal }) => apiGet('/api/documents', documentsSchema, signal),
    staleTime: 15_000,
  })
}

export function useReportsQuery() {
  return useQuery({
    queryKey: ['briefing-reports'],
    queryFn: ({ signal }) => apiGet('/api/agent-reports?limit=30', reportsSchema, signal),
    staleTime: 15_000,
  })
}

/** Reports the user has not confirmed as seen, newest first. */
export function useUnreadReportsQuery() {
  return useQuery({
    queryKey: ['briefing-reports', 'unread'],
    queryFn: ({ signal }) =>
      apiGet('/api/agent-reports?unseen=true&limit=50', reportsSchema, signal),
    staleTime: 15_000,
    refetchInterval: 30_000,
  })
}

export function useJobDefinitionsQuery() {
  return useQuery({
    queryKey: ['briefing-job-definitions'],
    queryFn: ({ signal }) => apiGet('/api/jobs/definitions', jobDefinitionsSchema, signal),
    staleTime: 60_000,
  })
}

export function useRunJobMutation() {
  const invalidate = useInvalidateForge()
  return useMutation({
    mutationFn: (body: JobRunBody) => apiPost('/api/jobs/run', body, jobRunSchema),
    onSuccess: invalidate,
  })
}
