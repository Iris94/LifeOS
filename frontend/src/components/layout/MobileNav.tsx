import { Menu } from 'lucide-react'
import { NavLink } from 'react-router'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { Sheet, SheetContent, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { useUiStore } from '@/stores/ui-store'
import { cn } from '@/lib/utils'
import type { NavGroup } from './nav-config'
import { SETTINGS_NAV_ITEM } from './nav-config'
import { NavItem } from './NavItem'
import { SidebarClock } from './SidebarClock'

const SettingsGlyph = SETTINGS_NAV_ITEM.icon

interface MobileNavProps {
  groups: NavGroup[]
}

/** Hamburger + left Sheet navigation below the md breakpoint. */
export function MobileNav({ groups }: MobileNavProps) {
  const open = useUiStore((state) => state.mobileNavOpen)
  const setOpen = useUiStore((state) => state.setMobileNavOpen)
  const close = () => setOpen(false)

  return (
    <div className="md:hidden">
      <Button
        type="button"
        variant="icon"
        size="icon"
        aria-label="Open navigation"
        aria-expanded={open}
        onClick={() => setOpen(true)}
      >
        <Menu />
      </Button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent
          side="left"
          className="w-70 border-(--edge) bg-(--surface-pop) text-(--text) shadow-[var(--highlight),var(--shadow-pop)]"
        >
          <SheetHeader>
            <SheetTitle className="text-left font-heading text-[17px] font-semibold tracking-[0.24em] text-(--text) uppercase">
              Life OS
            </SheetTitle>
          </SheetHeader>
          <nav aria-label="Main" className="flex flex-col gap-4 px-4 pb-6">
            {groups.map((group) => (
              <div key={group.title}>
                <div className="section-label px-3 pb-2">{group.title}</div>
                <div className="flex flex-col gap-1">
                  {group.items.map((item) => (
                    <NavItem key={item.to} {...item} onClick={close} />
                  ))}
                </div>
              </div>
            ))}

            {/* Settings icon + clock, mirroring the desktop sidebar footer. */}
            <div>
              <Separator className="mx-1 mb-3 bg-(--edge)" />
              <div className="flex items-center gap-2 px-3">
                <NavLink
                  to={SETTINGS_NAV_ITEM.to}
                  aria-label={SETTINGS_NAV_ITEM.label}
                  onClick={close}
                  className={({ isActive }) =>
                    cn(
                      'flex size-11 shrink-0 items-center justify-center transition-colors duration-150',
                      isActive
                        ? 'cut-sm bg-(--gold) text-(--on-gold)'
                        : 'text-(--text-muted) hover:bg-(--secondary-hover) hover:text-(--text)',
                    )
                  }
                >
                  <SettingsGlyph className="size-[18px]" aria-hidden="true" />
                </NavLink>
                <SidebarClock />
              </div>
            </div>
          </nav>
        </SheetContent>
      </Sheet>
    </div>
  )
}
