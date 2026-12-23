import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { apiGet, apiPost, apiPostStream } from '@/lib/api-client'
import {
  briefingSchema,
  chatActionSchema,
  chatActionsSchema,
  chatConversationsSchema,
  chatHistorySchema,
  chatResponseSchema,
  chatStreamEventSchema,
  eventsCountSchema,
  eventsSeenSchema,
  type Briefing,
  type ChatResponse,
  type ChatStreamEvent,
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

/** Unseen domain events (sidebar badge on Overview). */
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
      void queryClient.invalidateQueries({ queryKey: ['briefing-reports'] })
      void queryClient.invalidateQueries({ queryKey: ['briefing-proposals'] })
    },
  })
}

export interface ChatInput {
  message: string
  /** Target agent slug; Neuro when omitted. */
  agent?: string
  /** Active chat session; the backend scopes recent context to it. */
  conversation_id?: string | null
  /** When set, the turn revises this pending proposal (Modify with agent). */
  proposal_id?: string | null
  /** When set, the turn answers a sub-agent's entry clarification; Neuro
   * delegates it back to `agent_slug` behind the scenes. */
  clarification?: {
    question: string
    title: string
    agent_slug?: string
    context?: Record<string, unknown>
  } | null
}

/** Real chat: POST /api/chat {message, agent} -> the chosen agent (backend).
 * Neuro context comes from its memory and the domain documents; a worker
 * agent gets only its own domain document. */
export function useChatHistoryQuery(agent: string, conversationId: string | null) {
  return useQuery({
    queryKey: ['chat-history', agent, conversationId],
    queryFn: ({ signal }) =>
      apiGet(
        `/api/chat/history?agent=${encodeURIComponent(agent)}&limit=200&conversation_id=${encodeURIComponent(conversationId ?? '')}`,
        chatHistorySchema,
        signal,
      ),
    staleTime: 0,
    // Without an id the API answers with every message ever sent; a new
    // chat has no history to show.
    enabled: conversationId !== null,
  })
}

export function useConversationsQuery(agent: string) {
  return useQuery({
    queryKey: ['chat-conversations', agent],
    queryFn: ({ signal }) =>
      apiGet(
        `/api/chat/conversations?agent=${encodeURIComponent(agent)}`,
        chatConversationsSchema,
        signal,
      ),
    staleTime: 0,
  })
}

/**
 * Streaming chat turn: phase events (routed / summary / failed) go to
 * `onEvent` as they arrive; resolves with the final ChatResponse.
 * An error event (or a stream that ends without a final) throws, so
 * callers keep the typed text exactly like the JSON path.
 */
export async function sendChatStream(
  body: ChatInput,
  onEvent: (event: ChatStreamEvent) => void,
): Promise<ChatResponse> {
  let final: ChatResponse | null = null
  let errorDetail: string | null = null
  await apiPostStream<ChatInput, unknown>('/api/chat?stream=true', body, (raw) => {
    const event = chatStreamEventSchema.parse(raw)
    if (event.type === 'final' && event.response) {
      final = event.response
      return
    }
    if (event.type === 'error') {
      errorDetail = event.detail ?? 'Chat failed.'
      return
    }
    onEvent(event)
  })
  if (errorDetail) throw new Error(errorDetail)
  if (!final) throw new Error('Chat stream ended without a reply.')
  return final
}

export function useChatActionsQuery(conversationId: string | null) {
  return useQuery({
    queryKey: ['chat-actions', conversationId],
    queryFn: ({ signal }) =>
      apiGet(
        `/api/chat/actions?conversation_id=${encodeURIComponent(conversationId ?? '')}`,
        chatActionsSchema,
        signal,
      ),
    staleTime: 0,
    enabled: conversationId !== null,
  })
}

/** Lists from outside or from Settings, which no chat turn can change. */
const NOT_CHANGED_BY_CHAT = new Set<unknown>([
  'body-exercises',
  'car-makes',
  'car-models',
  'car-vin',
  'domains',
  'integrations',
  'providers',
])

/** Agents write through the chat in every domain, and one message may reach
 * several. Everything on screen is asked for again; the rest only when it
 * is opened. */
export function refreshAfterChat(queryClient: QueryClient) {
  void queryClient.invalidateQueries({
    predicate: ({ queryKey }) => !NOT_CHANGED_BY_CHAT.has(queryKey[0]),
  })
}

export type ChatActionDecision = 'confirm' | 'dismiss' | 'undo'

export function useChatActionMutation(decision: ChatActionDecision) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (actionId: string) =>
      apiPost(`/api/chat/actions/${actionId}/${decision}`, undefined, chatActionSchema),
    onSuccess: () => refreshAfterChat(queryClient),
  })
}

export function useChatMutation() {
  const queryClient = useQueryClient()
  return useMutation<ChatResponse, Error, ChatInput>({
    mutationFn: (body) => apiPost('/api/chat', body, chatResponseSchema),
    onSuccess: () => refreshAfterChat(queryClient),
  })
}
