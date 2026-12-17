import { TriangleMark } from '@/components/brand/TriangleMark'
import { useDayPhase } from '@/hooks/useDayPhase'
import { formatLongDate } from '@/lib/format'
import { MobileNav } from './MobileNav'
import { NAV_GROUPS } from './nav-config'

/**
 * Transparent header of the main column: hamburger (phones) and logo. 3rem high on laptops, 3.75rem from
 * 1600px, where the logo is larger too. Neuro lives in its own column next
 * to it (AgentColumn). Date/greeting lines show below `laptop`.
 */
export function AppHeader() {
  const { greeting, now } = useDayPhase()

  return (
    <header className="relative z-20 flex shrink-0 items-center py-3 laptop:h-12 laptop:pb-0 desktop:h-15">
      {/* Logo at every size; date/greeting only below `laptop`. */}
      <div className="flex items-center gap-3">
        <MobileNav groups={NAV_GROUPS} />
        <div>
          <div className="flex items-center gap-2.5">
            <TriangleMark
              direction="down"
              variant="outline"
              className="size-[18px] shrink-0 text-gold desktop:size-[22px]"
            />
            <p className="font-heading text-[19px] leading-tight font-semibold tracking-[0.24em] text-text desktop:text-[23px]">
              LIFE OS
            </p>
          </div>
          <p className="mt-0.5 text-[13px] leading-tight text-text-muted laptop:hidden">
            {formatLongDate(now)}
          </p>
          <p className="mt-0.5 text-sm text-text-muted laptop:hidden">{greeting}.</p>
        </div>
      </div>
    </header>
  )
}
