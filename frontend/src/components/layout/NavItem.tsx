import type { LucideIcon } from 'lucide-react'
import { NavLink, useLocation } from 'react-router'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { TriangleMark } from '@/components/brand/TriangleMark'
import { cn } from '@/lib/utils'

export interface NavItemProps {
  to: string
  label: string
  icon: LucideIcon
  collapsed?: boolean
  onClick?: () => void
}

export function NavItem({
  to,
  label,
  icon: Icon,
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
      aria-current={isActive ? 'page' : undefined}
      className={cn(
        'relative flex min-h-11 items-center gap-3 px-3 text-sm transition-colors duration-150',
        collapsed && 'justify-center px-0',
        // Solid gold active state (never a translucent wash); inactive hover
        // is the anchor rule: text darkens + solid gold underline.
        isActive
          ? 'cut-sm bg-(--gold) font-semibold text-(--on-gold) shadow-[var(--highlight)]'
          : 'rounded-[6px] text-(--text-muted) hover:text-(--text) hover:underline hover:decoration-(--underline) hover:decoration-2 hover:underline-offset-[5px]',
      )}
    >
      <Icon className="size-[18px] shrink-0" aria-hidden="true" />
      {!collapsed && (
        <>
          <span className="truncate">{label}</span>
          {isActive && (
            <TriangleMark
              direction="left"
              size={8}
              className="ml-auto shrink-0 text-(--on-gold)"
            />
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
