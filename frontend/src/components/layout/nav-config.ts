import { Dumbbell, LayoutDashboard, Settings, type LucideIcon } from 'lucide-react'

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
