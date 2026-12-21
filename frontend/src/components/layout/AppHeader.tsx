import { TriangleMark } from '@/components/brand/TriangleMark'
import { NeuroBubble } from '@/components/agent/NeuroBubble'
import { useDayPhase } from '@/hooks/useDayPhase'
import { formatLongDate } from '@/lib/format'
import { MobileNav } from './MobileNav'
import { NAV_GROUPS } from './nav-config'

/**
 * Header of the main column. Below `laptop` it is a three-column grid:
 * hamburger left, LIFE OS + date/greeting centred. From `laptop` it is
 * the plain left-aligned logo row, 3rem high (3.75rem from 1600px).
 * Neuro's avatar is absolutely positioned at the top-right at every
 * size (experiment: no reserved avatar column — the avatar hangs over
 * the header's bottom edge and overlaps the content corner on smaller
 * laptop widths; revert by restoring the AgentColumn in AppShell).
 */
export function AppHeader() {
  const { greeting, now } = useDayPhase()

  return (
    <header className="relative z-20 grid shrink-0 grid-cols-[2.75rem_1fr_2.75rem] items-center py-3 laptop:flex laptop:h-12 laptop:pb-0 desktop:h-15">
      <div className="justify-self-start">
        <MobileNav groups={NAV_GROUPS} />
      </div>

      {/* Brand centred on phones, left-aligned from laptop up. */}
      <div className="flex flex-col items-center justify-self-center laptop:items-start laptop:justify-self-start">
        <div className="flex items-center justify-center gap-2.5 laptop:justify-start">
          <TriangleMark
            direction="down"
            variant="outline"
            className="size-[18px] shrink-0 text-gold desktop:size-[22px]"
          />
          <p className="font-heading text-[19px] leading-tight font-semibold tracking-[0.24em] text-text desktop:text-[23px]">
            LIFE OS
          </p>
        </div>
        <p className="mt-0.5 text-center text-[13px] leading-tight text-text-muted laptop:hidden">
          {formatLongDate(now)}
        </p>
        <p className="mt-0.5 text-center text-sm text-text-muted laptop:hidden">
          {greeting}.
        </p>
      </div>

      {/* Neuro avatar: absolute over the header's top-right corner at
          every size; the bubble anchors to this wrapper and opens left. */}
      <div className="absolute top-1 right-3 z-40 laptop:top-2 laptop:right-5 desktop:top-3">
        <NeuroBubble avatarClassName="size-10 laptop:size-24 desktop:size-28" />
      </div>
    </header>
  )
}
