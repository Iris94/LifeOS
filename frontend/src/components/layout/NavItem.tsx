import type { LucideIcon } from 'lucide-react'
import { NavLink } from 'react-router'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

export interface NavItemProps {
  to: string
  label: string
  icon: LucideIcon
  collapsed?: boolean
  onClick?: () => void
}

export function NavItem({ to, label, icon: Icon, collapsed = false, onClick }: NavItemProps) {
  const link = (
    <NavLink
      to={to}
      end={to === '/'}
      onClick={onClick}
      aria-label={collapsed ? label : undefined}
      className={({ isActive }) =>
        cn(
          'flex min-h-11 items-center gap-3 rounded-(--radius-nav) px-3 text-[15px] transition-colors',
          collapsed && 'justify-center px-0',
          isActive
            ? 'bg-(--accent) font-semibold text-(--accent-fg)'
            : 'text-(--text-muted) hover:bg-(--glass-bg) hover:text-(--text)',
        )
      }
    >
      <Icon className="size-5 shrink-0" aria-hidden="true" />
      {!collapsed && <span className="truncate">{label}</span>}
    </NavLink>
  )

  if (!collapsed) return link

  return (
    <Tooltip delayDuration={0}>
      <TooltipTrigger asChild>{link}</TooltipTrigger>
      <TooltipContent side="right">{label}</TooltipContent>
    </Tooltip>
  )
}
