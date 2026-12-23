import {
  CalendarDays,
  CarFront,
  Crosshair,
  Dumbbell,
  FolderGit2,
  LayoutDashboard,
  Settings,
  Target,
  Users,
  Wallet,
  type LucideIcon,
} from 'lucide-react'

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
      // Overview is the inbox: its badge counts pending proposals and
      // unread reports.
      { to: '/', label: 'Overview', icon: LayoutDashboard },
      { to: '/body', label: 'Body', icon: Dumbbell },
      { to: '/finances', label: 'Finances', icon: Wallet },
      { to: '/car', label: 'Car', icon: CarFront },
      { to: '/goals', label: 'Goals', icon: Target },
      { to: '/schedule', label: 'Schedule', icon: CalendarDays },
    ],
  },
  {
    title: 'Work',
    items: [
      { to: '/projects', label: 'Projects', icon: FolderGit2 },
      { to: '/hunt', label: 'Hunt', icon: Crosshair },
    ],
  },
  {
    title: 'Council',
    items: [
      // Council is always last: it exists only while a session is on
      // stage, and its badge marks an unseen council.
      { to: '/council', label: 'Council', icon: Users },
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
