import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api-client'
import {
  categoriesSchema,
  categorySchema,
  dayStatsSchema,
  groupStatsSchema,
  paginatedTransactionsSchema,
  subscriptionSchema,
  subscriptionsSchema,
  summarySchema,
  transactionSchema,
  type SubscriptionBody,
  type TransactionBody,
  type TransactionPatchBody,
} from './schemas'
import { jobRunSchema } from '@/features/briefing/schemas'

export function useFinanceSummaryQuery(asOf?: string) {
  return useQuery({
    queryKey: ['finances-summary', asOf ?? ''],
    queryFn: ({ signal }) =>
      apiGet(
        `/api/finances/summary${asOf ? `?as_of=${asOf}` : ''}`,
        summarySchema,
        signal,
      ),
    staleTime: 15_000,
  })
}

export function useDayStatsQuery(start: string, end: string, enabled = true) {
  return useQuery({
    queryKey: ['finances-stats-day', start, end],
    queryFn: ({ signal }) =>
      apiGet(
        `/api/finances/stats?start=${start}&end=${end}&group_by=day`,
        dayStatsSchema,
        signal,
      ),
    staleTime: 15_000,
    enabled,
  })
}

export function useGroupStatsQuery(start: string, end: string, enabled = true) {
  return useQuery({
    queryKey: ['finances-stats-group', start, end],
    queryFn: ({ signal }) =>
      apiGet(
        `/api/finances/stats?start=${start}&end=${end}&group_by=group`,
        groupStatsSchema,
        signal,
      ),
    staleTime: 15_000,
    enabled,
  })
}

export function useCategoriesQuery() {
  return useQuery({
    queryKey: ['finances-categories'],
    queryFn: ({ signal }) => apiGet('/api/finances/categories', categoriesSchema, signal),
    staleTime: 60_000,
  })
}

export function useSubscriptionsQuery() {
  return useQuery({
    queryKey: ['finances-subscriptions'],
    queryFn: ({ signal }) =>
      apiGet('/api/finances/subscriptions', subscriptionsSchema, signal),
    staleTime: 15_000,
  })
}

export function useTransactionsQuery(limit: number, offset: number, enabled = true) {
  return useQuery({
    queryKey: ['finances-transactions', limit, offset],
    queryFn: ({ signal }) =>
      apiGet(
        `/api/finances/transactions?limit=${limit}&offset=${offset}`,
        paginatedTransactionsSchema,
        signal,
      ),
    staleTime: 15_000,
    enabled,
  })
}

export function useTransactionsInfiniteQuery(limit = 10, enabled = true) {
  return useInfiniteQuery({
    queryKey: ['finances-transactions', 'infinite', limit],
    initialPageParam: 0,
    queryFn: ({ signal, pageParam }) =>
      apiGet(
        `/api/finances/transactions?limit=${limit}&offset=${pageParam}`,
        paginatedTransactionsSchema,
        signal,
      ),
    getNextPageParam: (lastPage, allPages) => {
      const fetched = allPages.reduce((count, page) => count + page.items.length, 0)
      return fetched < lastPage.total ? fetched : undefined
    },
    staleTime: 15_000,
    enabled,
  })
}

function useInvalidateFinances() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['finances-summary'] })
    void queryClient.invalidateQueries({ queryKey: ['finances-stats-day'] })
    void queryClient.invalidateQueries({ queryKey: ['finances-stats-group'] })
    void queryClient.invalidateQueries({ queryKey: ['finances-transactions'] })
    void queryClient.invalidateQueries({ queryKey: ['finances-subscriptions'] })
    void queryClient.invalidateQueries({ queryKey: ['finances-categories'] })
  }
}

export function useCreateCategoryMutation() {
  const invalidate = useInvalidateFinances()
  return useMutation({
    mutationFn: (body: { name: string; group: string; merchant_keywords?: string[] }) =>
      apiPost('/api/finances/categories', body, categorySchema),
    onSuccess: invalidate,
  })
}

export function useCreateTransactionMutation() {
  const invalidate = useInvalidateFinances()
  return useMutation({
    mutationFn: (body: TransactionBody) =>
      apiPost('/api/finances/transactions', body, transactionSchema),
    onSuccess: invalidate,
  })
}

export function useUpdateTransactionMutation() {
  const invalidate = useInvalidateFinances()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: TransactionPatchBody }) =>
      apiPatch(`/api/finances/transactions/${id}`, body, transactionSchema),
    onSuccess: invalidate,
  })
}

export function useDeleteTransactionMutation() {
  const invalidate = useInvalidateFinances()
  return useMutation({
    mutationFn: (id: string) => apiDelete(`/api/finances/transactions/${id}`),
    onSuccess: invalidate,
  })
}

export function useCreateSubscriptionMutation() {
  const invalidate = useInvalidateFinances()
  return useMutation({
    mutationFn: (body: SubscriptionBody) =>
      apiPost('/api/finances/subscriptions', body, subscriptionSchema),
    onSuccess: invalidate,
  })
}

export function useDeleteSubscriptionMutation() {
  const invalidate = useInvalidateFinances()
  return useMutation({
    mutationFn: (id: string) => apiDelete(`/api/finances/subscriptions/${id}`),
    onSuccess: invalidate,
  })
}

export function useMarkPaidMutation() {
  const invalidate = useInvalidateFinances()
  return useMutation({
    mutationFn: ({ id, amount, occurredAt }: { id: string; amount: number; occurredAt: string }) =>
      apiPost(
        `/api/finances/subscriptions/${id}/mark-paid`,
        { amount_bam: amount, occurred_at: occurredAt },
        transactionSchema,
      ),
    onSuccess: invalidate,
  })
}

export function useRunFinanceJobMutation() {
  const invalidate = useInvalidateFinances()
  return useMutation({
    mutationFn: (cadence: string) =>
      apiPost(
        '/api/jobs/run',
        { domain: 'finances', cadence, as_of: new Date().toISOString().slice(0, 10), force: true },
        jobRunSchema,
      ),
    onSuccess: invalidate,
  })
}
