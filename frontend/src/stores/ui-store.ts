import { create } from 'zustand'
import { createJSONStorage, persist, type StateStorage } from 'zustand/middleware'

export type DayPhase = 'day' | 'night'

/** localStorage access that never throws (private mode, quota, etc.). */
const safeStorage: StateStorage = {
  getItem: (name) => {
    try {
      return window.localStorage.getItem(name)
    } catch {
      return null
    }
  },
  setItem: (name, value) => {
    try {
      window.localStorage.setItem(name, value)
    } catch {
      // Ignore storage failures; UI state is non-critical.
    }
  },
  removeItem: (name) => {
    try {
      window.localStorage.removeItem(name)
    } catch {
      // Ignore storage failures.
    }
  },
}

export interface ChatThreadMessage {
  id: string
  role: 'user' | 'agent'
  /** Speaker/target agent slug ('neuro' when unset). */
  agent?: string
  /** Delegated domain agent's short summary, on the final reply. */
  summary?: string
  /**
   * Turn this session message belongs to. For agent segments of a
   * delegated turn this is the stored assistant message id, so the
   * merge drops the segments once DB history for the turn exists;
   * for the optimistic user bubble it is a local turn id.
   */
  turnId?: string
  text: string
  at: number
}

/** The pending proposal a chat turn revises (Modify with agent), if any. */
export interface ChatModifyContext {
  proposalId: string
  title: string
  agentSlug: string
  kind?: string
  payload?: Record<string, unknown>
  /** Agent already revised the proposal this chat; Accept/Reject follows. */
  revised?: boolean
}

/** Live phase of a streaming chat turn: which agent is working now and
 * what it is doing ("Contacting Summit"). `summary` carries the handed-
 * back delegation text once the worker finishes. Session only. */
export interface ChatPhase {
  agent: string
  label: string
  summary?: string
}

/** A sub-agent's question about a just-saved entry (Korak 11), if the
 * user came in via a clarification prompt. */
export interface ChatClarifyContext {
  agentSlug: string
  question: string
  title: string
}

interface UiState {
  phaseOverride: DayPhase | null
  mobileNavOpen: boolean
  /** Fullscreen chat overlay open (session only, never persisted). */
  chatOpen: boolean
  /** Session chat thread (session only; durable memory lives in the DB). */
  chatMessages: ChatThreadMessage[]
  /** Agent the chat composer talks to (session only). */
  chatAgent: string
  /**
   * Active Neuro conversation (chat session) id, generated client-side;
   * null until the first message of a new chat. Lives in sessionStorage:
   * the same browser session resumes it, a new browser session starts a
   * fresh conversation (old ones stay reachable via chat history).
   */
  activeConversationId: string | null
  /** Proposal being revised through chat (session only), if the user came
   * in via Overview → Modify. */
  chatModify: ChatModifyContext | null
  /** Entry clarification being answered in chat (session only). */
  chatClarify: ChatClarifyContext | null
  /** Footer-chat request in flight (kept separate from event pending). */
  chatPending: boolean
  /** Delegation phase of the streaming turn in flight, if any. */
  chatPhase: ChatPhase | null
  /** Latest Neuro chat reply shown in the header (not persisted). */
  agentMessage: string | null
  agentMessageAt: number | null
  /** When the message Neuro is answering was sent; null when none is. */
  agentPendingAt: number | null
  /** What the pending bubble is waiting for; null shows the default label. */
  agentPendingLabel: string | null
  /**
   * Monotonic generation of the latest bubble request. Only the newest
   * generation may resolve into the bubble; a late resolve from an
   * older request is ignored instead of overwriting the newer one.
   */
  agentGeneration: number
  /** The food entry whose running analysis is followed across pages. */
  watchedFoodId: string | null
  /** Generation that started following `watchedFoodId`. */
  watchedFoodGeneration: number | null
  setPhaseOverride: (phase: DayPhase | null) => void
  setMobileNavOpen: (open: boolean) => void
  setChatOpen: (open: boolean) => void
  setChatPending: (pending: boolean) => void
  setChatPhase: (phase: ChatPhase | null) => void
  setChatAgent: (slug: string) => void
  setActiveConversationId: (id: string | null) => void
  clearChatMessages: () => void
  setChatModify: (modify: ChatModifyContext | null) => void
  setChatClarify: (clarify: ChatClarifyContext | null) => void
  appendChatMessage: (
    role: ChatThreadMessage['role'],
    text: string,
    agent?: string,
    options?: { id?: string; summary?: string; turnId?: string },
  ) => void
  /** Starts a bubble request and returns its generation. */
  beginAgentReply: (label?: string) => number
  /**
   * Resolves a bubble request. With a generation, a stale resolve
   * (an older request finishing after a newer one started) is ignored.
   */
  setAgentMessage: (message: string | null, generation?: number) => void
  setWatchedFoodId: (id: string | null, generation?: number) => void
}

const CONVERSATION_SESSION_KEY = 'lifeos-conversation-id'

function readSessionConversationId(): string | null {
  try {
    return window.sessionStorage.getItem(CONVERSATION_SESSION_KEY)
  } catch {
    return null
  }
}

function writeSessionConversationId(id: string | null) {
  try {
    if (id) window.sessionStorage.setItem(CONVERSATION_SESSION_KEY, id)
    else window.sessionStorage.removeItem(CONVERSATION_SESSION_KEY)
  } catch {
    // Ignore storage failures; the conversation still works in-memory.
  }
}

export const useUiStore = create<UiState>()(
  persist(
    (set, get) => ({
      phaseOverride: null,
      mobileNavOpen: false,
      chatOpen: false,
      chatMessages: [],
      chatAgent: 'neuro',
      activeConversationId: readSessionConversationId(),
      chatModify: null,
      chatClarify: null,
      chatPending: false,
      chatPhase: null,
      agentMessage: null,
      agentMessageAt: null,
      agentPendingAt: null,
      agentPendingLabel: null,
      agentGeneration: 0,
      watchedFoodId: null,
      watchedFoodGeneration: null,
      setPhaseOverride: (phase) => set({ phaseOverride: phase }),
      setMobileNavOpen: (open) => set({ mobileNavOpen: open }),
      setChatOpen: (open) => set({ chatOpen: open }),
      setChatPending: (pending) => set({ chatPending: pending }),
      setChatPhase: (phase) => set({ chatPhase: phase }),
      setChatAgent: (slug) => set({ chatAgent: slug }),
      setActiveConversationId: (id) => {
        writeSessionConversationId(id)
        set({ activeConversationId: id })
      },
      clearChatMessages: () => set({ chatMessages: [] }),
      setChatModify: (modify) => set({ chatModify: modify }),
      setChatClarify: (clarify) => set({ chatClarify: clarify }),
      appendChatMessage: (role, text, agent, options) =>
        set((state) => ({
          chatMessages: [
            ...state.chatMessages,
            {
              id: options?.id ?? `${Date.now()}-${role}-${state.chatMessages.length}`,
              role,
              agent: agent ?? (role === 'user' ? state.chatAgent : 'neuro'),
              summary: options?.summary,
              turnId: options?.turnId,
              text,
              at: Date.now(),
            },
          ].slice(-50),
        })),
      beginAgentReply: (label?: string) => {
        const generation = get().agentGeneration + 1
        set({
          agentGeneration: generation,
          agentMessage: null,
          agentMessageAt: null,
          agentPendingAt: Date.now(),
          agentPendingLabel: label ?? null,
        })
        return generation
      },
      setAgentMessage: (message, generation) =>
        set((state) =>
          generation !== undefined && generation !== state.agentGeneration
            ? {}
            : {
                agentMessage: message,
                agentMessageAt: message ? Date.now() : null,
                agentPendingAt: null,
                agentPendingLabel: null,
              },
        ),
      setWatchedFoodId: (id, generation) =>
        set({
          watchedFoodId: id,
          watchedFoodGeneration: id === null ? null : (generation ?? get().watchedFoodGeneration),
        }),
    }),
    {
      name: 'lifeos-ui',
      storage: createJSONStorage(() => safeStorage),
      partialize: (state) => ({
        phaseOverride: state.phaseOverride,
        mobileNavOpen: state.mobileNavOpen,
        // activeConversationId deliberately NOT persisted: it lives in
        // sessionStorage so a new browser session starts a new chat.
      }),
      onRehydrateStorage: () => (state) => {
        // Older persisted blobs still carry a conversation id; the
        // session-storage value (or null for a new session) always wins.
        state?.setActiveConversationId(readSessionConversationId())
      },
    },
  ),
)
