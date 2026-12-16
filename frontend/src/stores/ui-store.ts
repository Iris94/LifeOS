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
  setPhaseOverride: (phase: DayPhase | null) => void
  setMobileNavOpen: (open: boolean) => void
  setAgentMessage: (message: string | null) => void
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      phaseOverride: null,
      mobileNavOpen: false,
      agentMessage: null,
      agentMessageAt: null,
      setPhaseOverride: (phase) => set({ phaseOverride: phase }),
      setMobileNavOpen: (open) => set({ mobileNavOpen: open }),
      setAgentMessage: (message) =>
        set({ agentMessage: message, agentMessageAt: message ? Date.now() : null }),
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
