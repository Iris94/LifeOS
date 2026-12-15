import { useMutation, useQuery } from '@tanstack/react-query'
import { apiGet, apiPost } from '@/lib/api-client'
import {
  briefingSchema,
  chatResponseSchema,
  dashboardSummarySchema,
  transactionsSchema,
  type Briefing,
  type ChatResponse,
  type DashboardSummary,
  type Transaction,
} from './schemas'

export function useDashboardSummaryQuery() {
  return useQuery<DashboardSummary>({
    queryKey: ['dashboard', 'summary'],
    queryFn: ({ signal }) => apiGet('/api/dashboard/summary', dashboardSummarySchema, signal),
    staleTime: 60_000,
  })
}

export function useBriefingQuery() {
  return useQuery<Briefing>({
    queryKey: ['dashboard', 'briefing'],
    queryFn: ({ signal }) => apiGet('/api/dashboard/briefing', briefingSchema, signal),
    staleTime: 60_000,
    refetchOnWindowFocus: true,
  })
}

export function useTransactionsQuery(limit = 5) {
  return useQuery<Transaction[]>({
    queryKey: ['transactions', { limit }],
    queryFn: ({ signal }) => apiGet(`/api/transactions?limit=${limit}`, transactionsSchema, signal),
    staleTime: 60_000,
  })
}

/** Phase 0 chat: calls the mock POST /api/chat and returns Neuro's reply. */
export function useChatMutation() {
  return useMutation<ChatResponse, Error, string>({
    mutationFn: (message) => apiPost('/api/chat', { message }, chatResponseSchema),
  })
}
