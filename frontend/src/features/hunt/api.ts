import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api-client'
import {
  huntEntriesSchema,
  huntEntrySchema,
  huntSchema,
  huntsSchema,
  type HuntBody,
  type HuntEntryStatus,
} from './schemas'

/** Every hunt query sits under this key. */
export const HUNT_KEY = 'hunt'

export function useHuntsQuery() {
  return useQuery({
    queryKey: [HUNT_KEY, 'list'],
    queryFn: ({ signal }) => apiGet('/api/hunt', huntsSchema, signal),
    staleTime: 15_000,
  })
}

export function useHuntEntriesQuery(huntId: string) {
  return useQuery({
    queryKey: [HUNT_KEY, 'entries', huntId],
    queryFn: ({ signal }) =>
      apiGet(`/api/hunt/${huntId}/entries?limit=200`, huntEntriesSchema, signal),
    staleTime: 15_000,
  })
}

/** A hunt change can move proposals, badges and the Overview inbox. */
function useInvalidateHunt() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['briefing-proposals'] })
    void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    return queryClient.invalidateQueries({ queryKey: [HUNT_KEY] })
  }
}

export function useCreateHuntMutation() {
  const onSuccess = useInvalidateHunt()
  return useMutation({
    mutationFn: (body: Partial<HuntBody>) => apiPost('/api/hunt', body, huntSchema),
    onSuccess,
  })
}

export function useUpdateHuntMutation() {
  const onSuccess = useInvalidateHunt()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: Partial<HuntBody> }) =>
      apiPatch(`/api/hunt/${id}`, body, huntSchema),
    onSuccess,
  })
}

export function useDeleteHuntMutation() {
  const onSuccess = useInvalidateHunt()
  return useMutation({
    mutationFn: (id: string) => apiDelete(`/api/hunt/${id}`),
    onSuccess,
  })
}

export function useSetEntryStatusMutation() {
  const onSuccess = useInvalidateHunt()
  return useMutation({
    mutationFn: ({
      huntId,
      entryId,
      status,
    }: {
      huntId: string
      entryId: string
      status: HuntEntryStatus
    }) => apiPatch(`/api/hunt/${huntId}/entries/${entryId}`, { status }, huntEntrySchema),
    onSuccess,
  })
}
