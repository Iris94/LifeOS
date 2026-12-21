import { Separator } from '@/components/ui/separator'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { cn } from '@/lib/utils'
import type { NavGroup } from './nav-config'
import { NavItem } from './NavItem'
import { SettingsLink } from './SettingsLink'
import { SidebarClock } from './SidebarClock'

interface SidebarProps {
  groups: NavGroup[]
  /** Unseen Briefing events, shown as a badge on the Briefing item. */
  briefingBadge?: number
  /** Unseen council session, shown as a badge on the Council item. */
  councilBadge?: number
  className?: string
}

export function Sidebar({ groups, briefingBadge, councilBadge, className }: SidebarProps) {
  return (
    <GlassPanel
      as="nav"
      variant="side"
      padding="none"
      aria-label="Main"
      className={cn(
        'flex h-full flex-col overflow-hidden p-2 min-[150rem]:p-4',
        className,
      )}
    >
      <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
        {groups.map((group, groupIndex) => (
          <div key={group.title} className={groupIndex > 0 ? 'mt-2' : undefined}>
            {groupIndex > 0 && <Separator className="bg-edge mx-1 mb-2" />}
            <div className="flex flex-col gap-1">
              {group.items.map((item) => (
                <NavItem
                  key={item.to}
                  {...item}
                  badge={
                    item.to === '/briefing'
                      ? briefingBadge
                      : item.to === '/council'
                        ? councilBadge
                        : undefined
                  }
                />
              ))}
            </div>
          </div>
        ))}
      </div>

      {/* Settings + clock pinned at the bottom while the nav list scrolls. */}
      <div className="shrink-0 pt-4">
        <Separator className="bg-edge mb-3" />
        <div className="flex items-center justify-between gap-1 pr-1.5 min-[150rem]:pr-0">
          <SettingsLink />
          <SidebarClock />
        </div>
      </div>
    </GlassPanel>
  )
}
