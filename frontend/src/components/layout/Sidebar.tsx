import { NavLink, useLocation } from 'react-router'
import { Separator } from '@/components/ui/separator'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { TriangleMark } from '@/components/brand/TriangleMark'
import { GlassPanel } from '@/components/widgets/GlassPanel'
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

  // Plain-string className (not NavLink's callback form): inside a Tooltip
  // trigger the callback form loses display:flex through the Radix Slot
  // merge, leaving the icon stuck at the top of its box instead of centered.
  const settingsLink = (
    <Tooltip delayDuration={0}>
      <TooltipTrigger asChild>
        <NavLink
          to={SETTINGS_NAV_ITEM.to}
          aria-label={SETTINGS_NAV_ITEM.label}
          aria-current={settingsActive ? 'page' : undefined}
          className={cn(
            'flex size-11 shrink-0 items-center justify-center transition-colors duration-150',
            settingsActive
              ? 'cut-sm bg-(--gold) text-(--on-gold)'
              : 'text-(--text-muted) hover:bg-(--secondary-hover) hover:text-(--text)',
          )}
        >
          <SettingsGlyph className="size-[18px]" aria-hidden="true" />
        </NavLink>
      </TooltipTrigger>
      <TooltipContent side="right">{SETTINGS_NAV_ITEM.label}</TooltipContent>
    </Tooltip>
  )

  return (
    <GlassPanel
      as="nav"
      variant="side"
      padding="none"
      aria-label="Main"
      className={cn('flex h-full flex-col overflow-hidden p-4', className)}
    >
      {/* Logo row: outline triangle pointing down next to the wordmark. */}
      {collapsed ? (
        <div className="flex justify-center pt-1 pb-4">
          <TriangleMark
            direction="down"
            variant="outline"
            size={18}
            className="text-(--gold-text)"
          />
        </div>
      ) : (
        <div className="flex items-center gap-2.5 px-2 pt-1 pb-4">
          <TriangleMark
            direction="down"
            variant="outline"
            size={18}
            className="shrink-0 text-(--gold-text)"
          />
          <span className="font-heading text-[20px] leading-none font-semibold tracking-[0.24em] text-(--text)">
            LIFE OS
          </span>
        </div>
      )}

      <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
        {groups.map((group, groupIndex) => (
          <div key={group.title} className={groupIndex > 0 ? 'mt-2' : undefined}>
            {collapsed ? (
              groupIndex > 0 && <Separator className="mx-1 mb-2 bg-(--edge)" />
            ) : (
              <div className={cn('section-label px-3 pb-2', groupIndex > 0 && 'pt-3')}>
                {group.title}
              </div>
            )}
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
        <Separator className={cn('mb-3 bg-(--edge)', collapsed && 'mx-1')} />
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
    </GlassPanel>
  )
}
