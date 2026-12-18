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
  text: string
  at: number
}

/** The pending proposal a chat turn revises (Briefing Modify), if any. */
export interface ChatModifyContext {
  proposalId: string
  title: string
  agentSlug: string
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
  /** Proposal being revised through chat (session only), if the user came
   * in via Briefing → Modify. */
  chatModify: ChatModifyContext | null
  /** Entry clarification being answered in chat (session only). */
  chatClarify: ChatClarifyContext | null
  /** Footer-chat request in flight (kept separate from event pending). */
  chatPending: boolean
  /** Latest Neuro chat reply shown in the header (not persisted). */
  agentMessage: string | null
  agentMessageAt: number | null
  /** When the message Neuro is answering was sent; null when none is. */
  agentPendingAt: number | null
  /** What the pending bubble is waiting for; null shows the default label. */
  agentPendingLabel: string | null
  /** The food entry whose running analysis is followed across pages. */
  watchedFoodId: string | null
  setPhaseOverride: (phase: DayPhase | null) => void
  setMobileNavOpen: (open: boolean) => void
  setChatOpen: (open: boolean) => void
  setChatPending: (pending: boolean) => void
  setChatAgent: (slug: string) => void
  setChatModify: (modify: ChatModifyContext | null) => void
  setChatClarify: (clarify: ChatClarifyContext | null) => void
  appendChatMessage: (
    role: ChatThreadMessage['role'],
    text: string,
    agent?: string,
    options?: { id?: string; summary?: string },
  ) => void
  beginAgentReply: (label?: string) => void
  setAgentMessage: (message: string | null) => void
  setWatchedFoodId: (id: string | null) => void
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      phaseOverride: null,
      mobileNavOpen: false,
      chatOpen: false,
      chatMessages: [],
      chatAgent: 'neuro',
      chatModify: null,
      chatClarify: null,
      chatPending: false,
      agentMessage: null,
      agentMessageAt: null,
      agentPendingAt: null,
      agentPendingLabel: null,
      watchedFoodId: null,
      setPhaseOverride: (phase) => set({ phaseOverride: phase }),
      setMobileNavOpen: (open) => set({ mobileNavOpen: open }),
      setChatOpen: (open) => set({ chatOpen: open }),
      setChatPending: (pending) => set({ chatPending: pending }),
      setChatAgent: (slug) => set({ chatAgent: slug }),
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
              text,
              at: Date.now(),
            },
          ].slice(-50),
        })),
      beginAgentReply: (label?: string) =>
        set({ agentPendingAt: Date.now(), agentPendingLabel: label ?? null }),
      setAgentMessage: (message) =>
        set({
          agentMessage: message,
          agentMessageAt: message ? Date.now() : null,
          agentPendingAt: null,
          agentPendingLabel: null,
        }),
      setWatchedFoodId: (id) => set({ watchedFoodId: id }),
    }),
    {
      name: 'lifeos-ui',
      storage: createJSONStorage(() => safeStorage),
      partialize: (state) => ({
        phaseOverride: state.phaseOverride,
        mobileNavOpen: state.mobileNavOpen,
      }),
    },
  ),
)
