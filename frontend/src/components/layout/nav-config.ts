import {
  Bot,
  BriefcaseBusiness,
  CarFront,
  HeartPulse,
  LayoutDashboard,
  Lightbulb,
  NotebookPen,
  Settings,
  Wallet,
  type LucideIcon,
} from 'lucide-react'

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
      { to: '/finances', label: 'Finances', icon: Wallet },
      { to: '/health', label: 'Health', icon: HeartPulse },
      { to: '/car', label: 'Car', icon: CarFront },
      { to: '/journal', label: 'Journal', icon: NotebookPen },
    ],
  },
  {
    title: 'Work',
    items: [
      { to: '/projects', label: 'Projects & ideas', icon: Lightbulb },
      { to: '/freelance', label: 'Freelance', icon: BriefcaseBusiness },
      { to: '/agents', label: 'Agents', icon: Bot },
      { to: '/settings', label: 'Settings', icon: Settings },
    ],
  },
]
