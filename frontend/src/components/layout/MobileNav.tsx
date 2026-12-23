import { Menu } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { Sheet, SheetContent, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { useUiStore } from '@/stores/ui-store'
import type { NavGroup } from './nav-config'
import { NavItem } from './NavItem'
import { SettingsLink } from './SettingsLink'
import { SidebarClock } from './SidebarClock'

interface MobileNavProps {
  groups: NavGroup[]
}

/** Hamburger + left Sheet navigation on phones and tablets (below `laptop`). */
export function MobileNav({ groups }: MobileNavProps) {
  const open = useUiStore((state) => state.mobileNavOpen)
  const setOpen = useUiStore((state) => state.setMobileNavOpen)
  const close = () => setOpen(false)

  return (
    <div className="laptop:hidden">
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
          className="w-70 border-edge bg-origin-border bg-surface-pop text-text shadow-raised-pop"
        >
          <SheetHeader>
            <SheetTitle className="text-left font-heading text-[17px] font-semibold tracking-[0.24em] text-text uppercase">
              Life OS
            </SheetTitle>
          </SheetHeader>
          <nav
            aria-label="Main"
            className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-4 pb-4"
          >
            {groups.map((group, index) => (
              <div key={group.title}>
                {index > 0 && <Separator className="bg-edge mx-1 mb-4" />}
                <div className="flex flex-col gap-1">
                  {group.items.map((item) => (
                    <NavItem key={item.to} {...item} onClick={close} />
                  ))}
                </div>
              </div>
            ))}

            <div className="mt-auto pt-4">
              <Separator className="mx-1 mb-3 bg-edge" />
              <div className="flex items-center justify-between gap-2 px-1">
                <SettingsLink onClick={close} />
                <SidebarClock />
              </div>
            </div>
          </nav>
        </SheetContent>
      </Sheet>
    </div>
  )
}
