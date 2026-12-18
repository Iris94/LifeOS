import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from '@/lib/api-client'
import {
  cashFlowSchema,
  categoriesSchema,
  domainLinkSchema,
  domainLinksSchema,
  overviewSchema,
  paginatedTransactionsSchema,
  transactionSchema,
  type DomainEntryBody,
  type LinkableDomain,
  type MonthlyKind,
  type TransactionBody,
  type TransactionPatchBody,
  type TransactionStatus,
} from './schemas'

const STALE_MS = 15_000

/** Every finance query sits under this key: one change moves every number. */
export const FINANCES_KEY = 'finances'

export function useOverviewQuery() {
  return useQuery({
    queryKey: [FINANCES_KEY, 'overview'],
    queryFn: ({ signal }) => apiGet('/api/finances/overview', overviewSchema, signal),
    staleTime: STALE_MS,
  })
}

export function useCashFlowQuery(days: string) {
  return useQuery({
    queryKey: [FINANCES_KEY, 'cash-flow', days],
    queryFn: ({ signal }) => apiGet(`/api/finances/cash-flow?days=${days}`, cashFlowSchema, signal),
    staleTime: STALE_MS,
    placeholderData: (previous) => previous,
  })
}

export function useCategoriesQuery() {
  return useQuery({
    queryKey: [FINANCES_KEY, 'categories'],
    queryFn: ({ signal }) => apiGet('/api/finances/categories', categoriesSchema, signal),
    staleTime: STALE_MS,
  })
}

function transactionsPath(month: string, search: string, limit: number, offset: number) {
  const params = new URLSearchParams({ month, limit: String(limit), offset: String(offset) })
  if (search) params.set('search', search)
  return `/api/finances/transactions?${params}`
}

export function useTransactionsQuery(
  month: string,
  search: string,
  limit: number,
  offset: number,
  enabled: boolean,
) {
  return useQuery({
    queryKey: [FINANCES_KEY, 'transactions', month, search, limit, offset],
    queryFn: ({ signal }) =>
      apiGet(transactionsPath(month, search, limit, offset), paginatedTransactionsSchema, signal),
    staleTime: STALE_MS,
    placeholderData: (previous) => previous,
    enabled,
  })
}

export function useTransactionsInfiniteQuery(
  month: string,
  search: string,
  limit: number,
  enabled: boolean,
) {
  return useInfiniteQuery({
    queryKey: [FINANCES_KEY, 'transactions', 'infinite', month, search, limit],
    initialPageParam: 0,
    queryFn: ({ signal, pageParam }) =>
      apiGet(
        transactionsPath(month, search, limit, pageParam),
        paginatedTransactionsSchema,
        signal,
      ),
    getNextPageParam: (lastPage, pages) => {
      const fetched = pages.reduce((count, page) => count + page.items.length, 0)
      return fetched < lastPage.total ? fetched : undefined
    },
    staleTime: STALE_MS,
    placeholderData: (previous) => previous,
    enabled,
  })
}

/** Waits for the fresh numbers, so a modal never closes over old ones. A
 * change can also settle a question waiting in Briefing. */
function useInvalidateFinances() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['briefing-proposals'] })
    void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    return queryClient.invalidateQueries({ queryKey: [FINANCES_KEY] })
  }
}

export function useCreateTransactionMutation() {
  const onSuccess = useInvalidateFinances()
  return useMutation({
    mutationFn: (body: TransactionBody) =>
      apiPost('/api/finances/transactions', body, transactionSchema),
    onSuccess,
  })
}

export function useUpdateTransactionMutation() {
  const onSuccess = useInvalidateFinances()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: TransactionPatchBody }) =>
      apiPatch(`/api/finances/transactions/${id}`, body, transactionSchema),
    onSuccess,
  })
}

export function useDeleteTransactionMutation() {
  const onSuccess = useInvalidateFinances()
  return useMutation({
    mutationFn: (id: string) => apiDelete(`/api/finances/transactions/${id}`),
    onSuccess,
  })
}

export function useSetStatusMutation() {
  const onSuccess = useInvalidateFinances()
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: TransactionStatus }) =>
      apiPost(`/api/finances/transactions/${id}/status`, { status }, transactionSchema),
    onSuccess,
  })
}

export function useRepeatMonthlyMutation() {
  const onSuccess = useInvalidateFinances()
  return useMutation({
    mutationFn: ({ id, kind }: { id: string; kind: MonthlyKind }) =>
      apiPost(`/api/finances/transactions/${id}/repeat`, { kind }, transactionSchema),
    onSuccess,
  })
}

export function useChangeMonthlyKindMutation() {
  const onSuccess = useInvalidateFinances()
  return useMutation({
    mutationFn: ({ itemId, kind }: { itemId: string; kind: MonthlyKind }) =>
      apiPatch(`/api/finances/monthly/${itemId}`, { kind }),
    onSuccess,
  })
}

export function useLinksQuery() {
  return useQuery({
    queryKey: [FINANCES_KEY, 'links'],
    queryFn: ({ signal }) => apiGet('/api/finances/links', domainLinksSchema, signal),
    staleTime: STALE_MS,
  })
}

export function useSetLinkMutation() {
  const onSuccess = useInvalidateFinances()
  return useMutation({
    mutationFn: ({ domain, connected }: { domain: LinkableDomain; connected: boolean }) =>
      apiPut(`/api/finances/links/${domain}`, { connected }, domainLinkSchema),
    onSuccess,
  })
}

export function useCreateDomainEntryMutation() {
  const onSuccess = useInvalidateFinances()
  return useMutation({
    mutationFn: (body: DomainEntryBody) =>
      apiPost('/api/finances/domain-entries', body, transactionSchema),
    onSuccess,
  })
}

export function useStopMonthlyMutation() {
  const onSuccess = useInvalidateFinances()
  return useMutation({
    mutationFn: (itemId: string) => apiDelete(`/api/finances/monthly/${itemId}`),
    onSuccess,
  })
}
