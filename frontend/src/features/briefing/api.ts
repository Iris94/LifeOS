import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FINANCES_KEY } from '@/features/finances/api'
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

export function useProposalsQuery(status: string | undefined = 'pending') {
  const params = new URLSearchParams()
  if (status) params.set('status', status)
  const query = params.toString()
  return useQuery({
    queryKey: ['briefing-proposals', status ?? ''],
    queryFn: ({ signal }) =>
      apiGet(`/api/proposals${query ? `?${query}` : ''}`, proposalsSchema, signal),
    staleTime: 15_000,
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
  }
}

export function useAcceptProposalMutation() {
  const invalidate = useInvalidateForge()
  return useMutation({
    mutationFn: ({ id, answer }: { id: string; answer?: FinanceAnswer }) =>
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
