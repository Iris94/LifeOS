import { Menu } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { useUiStore } from '@/stores/ui-store'
import type { NavGroup } from './nav-config'
import { NavItem } from './NavItem'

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
        variant="glass"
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
          className="w-70 border-(--glass-border) bg-(--glass-bg-strong) text-(--text)"
        >
          <SheetHeader>
            <SheetTitle className="text-left text-lg font-bold text-(--text)">Life OS</SheetTitle>
          </SheetHeader>
          <nav aria-label="Main" className="flex flex-col gap-4 px-4 pb-6">
            {groups.map((group) => (
              <div key={group.title}>
                <p className="px-3 pt-2 pb-1.5 text-[11px] font-semibold tracking-[0.14em] text-(--text-faint) uppercase">
                  {group.title}
                </p>
                <div className="flex flex-col gap-1">
                  {group.items.map((item) => (
                    <NavItem key={item.to} {...item} onClick={close} />
                  ))}
                </div>
              </div>
            ))}
          </nav>
        </SheetContent>
      </Sheet>
    </div>
  )
}
