import type { LucideIcon } from 'lucide-react'
import { NavLink, useLocation } from 'react-router'
import { TriangleMark } from '@/components/brand/TriangleMark'
import { cn } from '@/lib/utils'

export interface NavItemProps {
  to: string
  label: string
  icon: LucideIcon
  /** Waiting-item count shown as a badge (Overview, Council). */
  badge?: number
  onClick?: () => void
}

export function NavItem({
  to,
  label,
  icon: Icon,
  badge,
  onClick,
}: NavItemProps) {
  const { pathname } = useLocation()
  const end = to === '/'
  const isActive = end ? pathname === to : pathname === to || pathname.startsWith(`${to}/`)

  return (
    <NavLink
      to={to}
      end={end}
      onClick={onClick}
      aria-current={isActive ? 'page' : undefined}
      className={cn(
        'relative flex min-h-11 items-center px-3 text-sm transition-colors duration-150',
        // A badge needs its room in the narrow sidebar.
        badge ? 'gap-2' : 'gap-3',
        // Solid active state (gold at night, graphite with gold text by day;
        // never a translucent wash); inactive hover
        // is the anchor rule: text darkens + solid gold underline.
        isActive
          ? 'cut-sm bg-selected text-on-selected shadow-highlight font-semibold'
          : 'rounded-chip text-text-muted hover:text-text hover:decoration-underline hover:underline hover:decoration-2 hover:underline-offset-[5px]',
      )}
    >
      <Icon className="size-[18px] shrink-0" aria-hidden="true" />
          <span className="truncate">{label}</span>
          {badge !== undefined && badge > 0 ? (
            <span
              aria-label={`${badge} unseen events`}
              className={cn(
                '-mr-1.5 ml-auto flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full px-1.5 text-[11px] font-bold',
                isActive ? 'bg-on-selected text-selected' : 'bg-gold text-on-gold',
              )}
            >
              {badge > 99 ? '99+' : badge}
            </span>
          ) : (
            isActive && (
              <TriangleMark direction="left" size={8} className="text-on-selected ml-auto shrink-0" />
            )
          )}
    </NavLink>
  )
}
