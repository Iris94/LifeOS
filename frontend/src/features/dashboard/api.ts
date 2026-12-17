import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiGet, apiPost } from '@/lib/api-client'
import {
  briefingSchema,
  chatResponseSchema,
  eventsCountSchema,
  eventsSeenSchema,
  type Briefing,
  type ChatResponse,
} from './schemas'

export function useBriefingQuery() {
  return useQuery<Briefing>({
    queryKey: ['dashboard', 'briefing'],
    queryFn: ({ signal }) => apiGet('/api/dashboard/briefing', briefingSchema, signal),
    staleTime: 60_000,
    refetchOnWindowFocus: true,
    // New domain events regenerate today's briefing server-side; polling
    // lets the avatar bubble surface them without a reload.
    refetchInterval: 30_000,
  })
}

/** Unseen domain events (sidebar badge on Briefing). */
export function useEventsCountQuery() {
  return useQuery({
    queryKey: ['dashboard', 'events-count'],
    queryFn: ({ signal }) => apiGet('/api/dashboard/events/count', eventsCountSchema, signal),
    staleTime: 15_000,
    refetchOnWindowFocus: true,
    refetchInterval: 30_000,
  })
}

export function useMarkEventsSeenMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { report_ids: string[]; proposal_ids: string[] }) =>
      apiPost('/api/dashboard/events/seen', body, eventsSeenSchema),
    onSuccess: (data) => {
      queryClient.setQueryData(['dashboard', 'events-count'], { count: data.count })
      void queryClient.invalidateQueries({ queryKey: ['briefing-proposals'] })
    },
  })
}

export interface ChatInput {
  message: string
}

/** Real chat: POST /api/chat {message} -> Neuro (backend). Context comes
 * from Neuro's memory and the domain documents, not from the route. */
export function useChatMutation() {
  return useMutation<ChatResponse, Error, ChatInput>({
    mutationFn: ({ message }) => apiPost('/api/chat', { message }, chatResponseSchema),
  })
}
