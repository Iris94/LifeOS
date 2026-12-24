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
  /** Voice overlay open (session only, never persisted). */
  voiceOpen: boolean
  /** Neuro is speaking right now (briefing or voice reply). */
  speaking: boolean
  /** Text the browser refused to play without a click, waiting for Play. */
  blockedSpeech: string | null
  /** Session chat thread (session only; durable memory lives in the DB). */
  chatMessages: ChatThreadMessage[]
  /** Agent the chat composer talks to (session only). */
  chatAgent: string
  /**
   * Active Neuro conversation (chat session) id, generated client-side;
   * null until the first message of a new chat. Lives in sessionStorage:
   * the same tab resumes it for CHAT_IDLE_MS after its last use, otherwise
   * opening the chat starts a new one (old ones stay in the history).
   */
  activeConversationId: string | null
  /** When the active conversation was last used (ms), for the idle limit. */
  activeConversationAt: number
  /**
   * Set while the open chat was started by an event (Modify a proposal, an
   * agent's question about an entry). Such a chat is never stored, never in
   * the history and never reopened; `activeConversationId` stays untouched.
   */
  eventConversationId: string | null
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
  setVoiceOpen: (open: boolean) => void
  setSpeaking: (speaking: boolean) => void
  setChatPending: (pending: boolean) => void
  setChatPhase: (phase: ChatPhase | null) => void
  setChatAgent: (slug: string) => void
  /** Marks a conversation as the one in use right now. */
  setActiveConversationId: (id: string) => void
  /** Shows an ordinary conversation (null: a new, empty one). */
  openConversation: (id: string | null) => void
  /** Opens a clean, unstored chat for one event. */
  startEventChat: (context: { modify?: ChatModifyContext; clarify?: ChatClarifyContext }) => void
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

const CONVERSATION_SESSION_KEY = 'lifeos-conversation'

/**
 * A tab left open overnight, or restored by the browser, still has its
 * sessionStorage; after this long without a message it is a new session.
 */
export const CHAT_IDLE_MS = 4 * 60 * 60 * 1000

function readSessionConversation(): { id: string | null; at: number } {
  try {
    const stored = JSON.parse(window.sessionStorage.getItem(CONVERSATION_SESSION_KEY) ?? 'null')
    if (typeof stored?.id === 'string' && typeof stored.at === 'number') {
      return { id: stored.id, at: stored.at }
    }
  } catch {
    // Unreadable or blocked storage: start fresh.
  }
  return { id: null, at: 0 }
}

function writeSessionConversation(id: string | null, at: number) {
  try {
    if (id) window.sessionStorage.setItem(CONVERSATION_SESSION_KEY, JSON.stringify({ id, at }))
    else window.sessionStorage.removeItem(CONVERSATION_SESSION_KEY)
  } catch {
    // Ignore storage failures; the conversation still works in-memory.
  }
}

/** Leaves an event chat (or any chat) with nothing of it on screen. */
const CLEAN_CHAT = {
  chatMessages: [],
  chatModify: null,
  chatClarify: null,
  eventConversationId: null,
}

const storedConversation = readSessionConversation()

/** The conversation on screen: the event's own one, or the ordinary one. */
export function shownConversationId(
  state: Pick<UiState, 'eventConversationId' | 'activeConversationId'>,
): string | null {
  return state.eventConversationId ?? state.activeConversationId
}

export const useUiStore = create<UiState>()(
  persist(
    (set, get) => ({
      phaseOverride: null,
      mobileNavOpen: false,
      chatOpen: false,
      voiceOpen: false,
      speaking: false,
      blockedSpeech: null,
      chatMessages: [],
      chatAgent: 'neuro',
      activeConversationId: storedConversation.id,
      activeConversationAt: storedConversation.at,
      eventConversationId: null,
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
      setChatOpen: (open) => {
        const state = get()
        // The composer asks to open on every focus; only a real opening
        // decides which conversation is shown.
        if (!open || state.chatOpen) {
          set({ chatOpen: open })
          return
        }
        if (state.eventConversationId) set(CLEAN_CHAT)
        const idle = Date.now() - state.activeConversationAt > CHAT_IDLE_MS
        if (state.activeConversationId && idle && !state.chatPending) {
          state.openConversation(null)
        }
        set({ chatOpen: true })
      },
      setVoiceOpen: (open) => set({ voiceOpen: open }),
      setSpeaking: (speaking) => set({ speaking }),
      setChatPending: (pending) => set({ chatPending: pending }),
      setChatPhase: (phase) => set({ chatPhase: phase }),
      setChatAgent: (slug) => set({ chatAgent: slug }),
      setActiveConversationId: (id) => {
        const at = Date.now()
        writeSessionConversation(id, at)
        set({ activeConversationId: id, activeConversationAt: at })
      },
      openConversation: (id) => {
        const at = Date.now()
        writeSessionConversation(id, at)
        set({ ...CLEAN_CHAT, activeConversationId: id, activeConversationAt: at, chatPhase: null })
      },
      startEventChat: ({ modify, clarify }) =>
        set({
          ...CLEAN_CHAT,
          eventConversationId: crypto.randomUUID(),
          chatModify: modify ?? null,
          chatClarify: clarify ?? null,
          chatAgent: 'neuro',
          chatOpen: true,
        }),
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
      merge: (persisted, current) => {
        // Only these two: older blobs still carry a conversation id.
        const { phaseOverride, mobileNavOpen } = (persisted ?? {}) as Partial<UiState>
        return {
          ...current,
          phaseOverride: phaseOverride ?? current.phaseOverride,
          mobileNavOpen: mobileNavOpen ?? current.mobileNavOpen,
        }
      },
    },
  ),
)
