import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiGet, apiPost } from '@/lib/api-client'
import {
  briefingSchema,
  chatHistorySchema,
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
  /** Target agent slug; Neuro when omitted. */
  agent?: string
  /** When set, the turn revises this pending proposal (Briefing Modify). */
  proposal_id?: string | null
  /** When set, the turn answers a sub-agent's entry clarification. */
  clarification?: { question: string; title: string; context?: Record<string, unknown> } | null
}

/** Real chat: POST /api/chat {message, agent} -> the chosen agent (backend).
 * Neuro context comes from its memory and the domain documents; a worker
 * agent gets only its own domain document. */
export function useChatHistoryQuery(agent: string) {
  return useQuery({
    queryKey: ['chat-history', agent],
    queryFn: ({ signal }) =>
      apiGet(`/api/chat/history?agent=${encodeURIComponent(agent)}&limit=200`, chatHistorySchema, signal),
    staleTime: 0,
  })
}

export function useChatMutation() {
  const queryClient = useQueryClient()
  return useMutation<ChatResponse, Error, ChatInput>({
    mutationFn: (body) => apiPost('/api/chat', body, chatResponseSchema),
    onSuccess: (_response, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['chat-history'] })
      if (variables.proposal_id) {
        // The proposal changed in place; Briefing must show the revision.
        void queryClient.invalidateQueries({ queryKey: ['briefing-proposals'] })
      }
    },
  })
}
