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

interface UiState {
  phaseOverride: DayPhase | null
  mobileNavOpen: boolean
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
  beginAgentReply: (label?: string) => void
  setAgentMessage: (message: string | null) => void
  setWatchedFoodId: (id: string | null) => void
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      phaseOverride: null,
      mobileNavOpen: false,
      agentMessage: null,
      agentMessageAt: null,
      agentPendingAt: null,
      agentPendingLabel: null,
      watchedFoodId: null,
      setPhaseOverride: (phase) => set({ phaseOverride: phase }),
      setMobileNavOpen: (open) => set({ mobileNavOpen: open }),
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
