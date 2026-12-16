import { NavLink, useLocation } from 'react-router'
import { Separator } from '@/components/ui/separator'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'
import type { NavGroup } from './nav-config'
import { SETTINGS_NAV_ITEM } from './nav-config'
import { NavItem } from './NavItem'
import { SidebarClock } from './SidebarClock'

const SettingsGlyph = SETTINGS_NAV_ITEM.icon

interface SidebarProps {
  groups: NavGroup[]
  collapsed?: boolean
  className?: string
}

export function Sidebar({ groups, collapsed = false, className }: SidebarProps) {
  const { pathname } = useLocation()
  const settingsActive = pathname === SETTINGS_NAV_ITEM.to

  // Flattened 1-based indexes for the active item's HUD marker (01, 02, ...).
  const indexedGroups = groups.map((group, groupIndex) => {
    const groupOffset = groups
      .slice(0, groupIndex)
      .reduce((sum, earlier) => sum + earlier.items.length, 0)
    return {
      ...group,
      items: group.items.map((item, itemIndex) => ({
        ...item,
        index: groupOffset + itemIndex + 1,
      })),
    }
  })

  // Plain-string className (not NavLink's callback form): inside a Tooltip
  // trigger the callback form loses display:flex through the Radix Slot
  // merge, leaving the icon stuck at the top of its box instead of centered.
  const settingsLink = (
    <Tooltip delayDuration={0}>
      <TooltipTrigger asChild>
        <NavLink
          to={SETTINGS_NAV_ITEM.to}
          aria-label={SETTINGS_NAV_ITEM.label}
          className={cn(
            'flex size-11 shrink-0 items-center justify-center rounded-(--radius-nav) transition-colors',
            settingsActive
              ? 'bg-(--accent)/12 text-(--accent)'
              : 'text-(--text-muted) hover:bg-(--glass-bg) hover:text-(--text)',
          )}
        >
          <SettingsGlyph className="size-5" aria-hidden="true" />
        </NavLink>
      </TooltipTrigger>
      <TooltipContent side="right">{SETTINGS_NAV_ITEM.label}</TooltipContent>
    </Tooltip>
  )

  return (
    <nav
      aria-label="Main"
      className={cn(
        'flex h-full flex-col overflow-hidden rounded-2xl border border-(--accent)/25 bg-(--surface-firm) p-4 shadow-[var(--shadow-panel)] backdrop-blur-md',
        className,
      )}
    >
      <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
        {indexedGroups.map((group, groupIndex) => (
          <div key={group.title} className={groupIndex > 0 ? 'mt-2' : undefined}>
            {collapsed && groupIndex > 0 && <Separator className="mx-1 mb-2 bg-(--glass-border)" />}
            <div className="flex flex-col gap-1">
              {group.items.map((item) => (
                <NavItem key={item.to} {...item} collapsed={collapsed} />
              ))}
            </div>
          </div>
        ))}
      </div>

      {/* Settings icon + clock pinned at the bottom while the nav list scrolls. */}
      <div className="shrink-0 pt-4">
        <Separator className={cn('mb-3 bg-(--accent)/20', collapsed && 'mx-1')} />
        {collapsed ? (
          <div className="flex flex-col items-center gap-3">
            {settingsLink}
            <SidebarClock collapsed />
          </div>
        ) : (
          <div className="flex items-center gap-2 px-3">
            {settingsLink}
            <SidebarClock />
          </div>
        )}
      </div>
    </nav>
  )
}
