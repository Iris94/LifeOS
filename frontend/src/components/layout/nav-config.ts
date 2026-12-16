import { HeartPulse, LayoutDashboard, Settings, type LucideIcon } from 'lucide-react'

export interface NavItemConfig {
  to: string
  label: string
  icon: LucideIcon
}

export interface NavGroup {
  title: string
  items: NavItemConfig[]
}

export const NAV_GROUPS: NavGroup[] = [
  {
    title: 'Life',
    items: [
      { to: '/', label: 'Overview', icon: LayoutDashboard },
      { to: '/health', label: 'Health', icon: HeartPulse },
    ],
  },
]

/**
 * Settings is not part of the main navigation: it lives as an icon-only
 * link pinned to the sidebar footer, next to the clock.
 */
export const SETTINGS_NAV_ITEM: NavItemConfig = {
  to: '/settings',
  label: 'Settings',
  icon: Settings,
}
