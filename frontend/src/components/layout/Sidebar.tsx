import { ChevronsLeft, ChevronsRight } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { useUiStore } from '@/stores/ui-store'
import { cn } from '@/lib/utils'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import type { NavGroup } from './nav-config'
import { NavItem } from './NavItem'

interface SidebarProps {
  groups: NavGroup[]
  collapsed?: boolean
  className?: string
}

export function Sidebar({ groups, collapsed = false, className }: SidebarProps) {
  const sidebarCollapsed = useUiStore((state) => state.sidebarCollapsed)
  const toggleSidebar = useUiStore((state) => state.toggleSidebar)

  return (
    <GlassPanel
      as="nav"
      variant="strong"
      padding="sm"
      aria-label="Main"
      className={cn('flex h-full flex-col gap-1 rounded-none border-y-0 border-l-0', className)}
    >
      <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
        {groups.map((group, groupIndex) => (
          <div key={group.title} className={groupIndex > 0 ? 'mt-2' : undefined}>
            {collapsed ? (
              groupIndex > 0 && <Separator className="mx-1 mb-2 bg-(--glass-border)" />
            ) : (
              <p className="px-3 pt-3 pb-1.5 text-[11px] font-semibold tracking-[0.14em] text-(--text-faint) uppercase">
                {group.title}
              </p>
            )}
            <div className="flex flex-col gap-1">
              {group.items.map((item) => (
                <NavItem key={item.to} {...item} collapsed={collapsed} />
              ))}
            </div>
          </div>
        ))}
      </div>

      {/* Collapse toggle only makes sense where the full sidebar can show. */}
      <div className="hidden shrink-0 pt-4 lg:block">
        <Separator className="mb-2 bg-(--glass-border)" />
        <Button
          type="button"
          variant="ghost"
          size="icon"
          onClick={toggleSidebar}
          aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className={cn('w-full', collapsed && 'mx-auto')}
        >
          {sidebarCollapsed ? <ChevronsRight /> : <ChevronsLeft />}
        </Button>
      </div>
    </GlassPanel>
  )
}
