import { CalendarDays, CarFront, Dumbbell, Inbox, LayoutDashboard, Settings, Target, Users, Wallet, type LucideIcon } from 'lucide-react'

export interface NavItemConfig {
  to: string
  label: string
  icon: LucideIcon
}

export interface NavGroup {
  /** Identifies the group; not shown in the navigation. */
  title: string
  items: NavItemConfig[]
}

export const NAV_GROUPS: NavGroup[] = [
  {
    title: 'Life',
    items: [
      { to: '/', label: 'Overview', icon: LayoutDashboard },
      { to: '/body', label: 'Body', icon: Dumbbell },
      { to: '/finances', label: 'Finances', icon: Wallet },
      { to: '/car', label: 'Car', icon: CarFront },
      { to: '/goals', label: 'Goals', icon: Target },
      { to: '/schedule', label: 'Schedule', icon: CalendarDays },
      // Council sits above Briefing: it exists only while a session is
      // on stage, and its badge marks an unseen council.
      { to: '/council', label: 'Council', icon: Users },
      // Briefing is always last in the main navigation: Neuro's new
      // domain events and pending proposals land here, never above the
      // domains themselves. Its badge counts unseen events.
      { to: '/briefing', label: 'Briefing', icon: Inbox },
    ],
  },
]

/**
 * Settings is not part of the main navigation: it lives as an icon-only
 * link of its own (see SettingsLink).
 */
export const SETTINGS_NAV_ITEM: NavItemConfig = {
  to: '/settings',
  label: 'Settings',
  icon: Settings,
}
