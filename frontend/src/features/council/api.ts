import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiGet, apiPost } from '@/lib/api-client'
import { councilSchema, type Council } from './schemas'

export const COUNCIL_KEY = 'council'

/** The council currently on stage, or null between sessions. */
export function useCouncilQuery() {
  return useQuery({
    queryKey: [COUNCIL_KEY, 'latest'],
    queryFn: ({ signal }) => apiGet<Council | null>('/api/council/latest', councilSchema.nullable(), signal),
    staleTime: 15_000,
  })
}

/** Opening the Council route marks the session viewed (3-day exit). */
export function useMarkCouncilSeenMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      apiPost<undefined, Council>(`/api/council/${id}/seen`, undefined),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: [COUNCIL_KEY] })
    },
  })
}
