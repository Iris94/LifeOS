import { create } from 'zustand'
import { createJSONStorage, persist, type StateStorage } from 'zustand/middleware'

export type DayPhase = 'night' | 'morning' | 'afternoon' | 'evening'
export type ThemeMode = 'auto' | 'dark' | 'light'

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
  sidebarCollapsed: boolean
  phaseOverride: DayPhase | null
  themeMode: ThemeMode
  mobileNavOpen: boolean
  /** Latest Neuro chat reply shown in the header (not persisted). */
  agentMessage: string | null
  agentMessageAt: number | null
  setSidebarCollapsed: (collapsed: boolean) => void
  toggleSidebar: () => void
  setPhaseOverride: (phase: DayPhase | null) => void
  setThemeMode: (mode: ThemeMode) => void
  setMobileNavOpen: (open: boolean) => void
  setAgentMessage: (message: string | null) => void
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      sidebarCollapsed: false,
      phaseOverride: null,
      themeMode: 'auto',
      mobileNavOpen: false,
      agentMessage: null,
      agentMessageAt: null,
      setSidebarCollapsed: (collapsed) => set({ sidebarCollapsed: collapsed }),
      toggleSidebar: () => set((state) => ({ sidebarCollapsed: !state.sidebarCollapsed })),
      setPhaseOverride: (phase) => set({ phaseOverride: phase }),
      setThemeMode: (mode) => set({ themeMode: mode }),
      setMobileNavOpen: (open) => set({ mobileNavOpen: open }),
      setAgentMessage: (message) =>
        set({ agentMessage: message, agentMessageAt: message ? Date.now() : null }),
    }),
    {
      name: 'lifeos-ui',
      storage: createJSONStorage(() => safeStorage),
      partialize: (state) => ({
        sidebarCollapsed: state.sidebarCollapsed,
        phaseOverride: state.phaseOverride,
        themeMode: state.themeMode,
        mobileNavOpen: state.mobileNavOpen,
      }),
    },
  ),
)
