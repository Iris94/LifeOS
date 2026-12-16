import type { LucideIcon } from 'lucide-react'
import { NavLink, useLocation } from 'react-router'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

export interface NavItemProps {
  to: string
  label: string
  icon: LucideIcon
  /** 1-based position in the flattened nav, shown as a HUD marker when active. */
  index?: number
  collapsed?: boolean
  onClick?: () => void
}

export function NavItem({
  to,
  label,
  icon: Icon,
  index,
  collapsed = false,
  onClick,
}: NavItemProps) {
  const { pathname } = useLocation()
  const end = to === '/'
  const isActive = end ? pathname === to : pathname === to || pathname.startsWith(`${to}/`)

  // Plain-string className (not NavLink's callback form): in the collapsed
  // tooltip case the callback form loses display:flex through the Radix
  // Slot merge, leaving the icon stuck at the top of its box.
  const link = (
    <NavLink
      to={to}
      end={end}
      onClick={onClick}
      aria-label={collapsed ? label : undefined}
      className={cn(
        'relative flex min-h-11 items-center gap-3 rounded-(--radius-nav) px-3 text-[15px] transition-colors',
        collapsed && 'justify-center px-0',
        isActive
          ? 'rounded-xl bg-(--accent)/12 font-semibold text-(--accent)'
          : 'text-(--text-muted) hover:bg-(--glass-bg) hover:text-(--text)',
      )}
    >
      {isActive && (
        <span
          aria-hidden="true"
          className="absolute inset-y-2 left-0 w-[3px] rounded-full bg-(--accent)"
        />
      )}
      <Icon className="size-5 shrink-0" aria-hidden="true" />
      {!collapsed && (
        <>
          <span className="truncate">{label}</span>
          {isActive && index !== undefined && (
            <span
              aria-hidden="true"
              className="ml-auto font-mono text-[11px] tracking-[0.08em] text-(--accent)"
            >
              {String(index).padStart(2, '0')}
            </span>
          )}
        </>
      )}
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
