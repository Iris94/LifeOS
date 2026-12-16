import { useMutation, useQuery } from '@tanstack/react-query'
import { apiGet, apiPost } from '@/lib/api-client'
import { briefingSchema, chatResponseSchema, type Briefing, type ChatResponse } from './schemas'

export function useBriefingQuery() {
  return useQuery<Briefing>({
    queryKey: ['dashboard', 'briefing'],
    queryFn: ({ signal }) => apiGet('/api/dashboard/briefing', briefingSchema, signal),
    staleTime: 60_000,
    refetchOnWindowFocus: true,
  })
}

export interface ChatInput {
  message: string
  currentRoute: string
}

/** Real chat: POST /api/chat {message, current_route} -> Neuro (backend). */
export function useChatMutation() {
  return useMutation<ChatResponse, Error, ChatInput>({
    mutationFn: ({ message, currentRoute }) =>
      apiPost('/api/chat', { message, current_route: currentRoute }, chatResponseSchema),
  })
}
