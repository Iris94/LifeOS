import { Link } from 'react-router'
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
    <header className="laptop:flex laptop:h-12 laptop:pb-0 desktop:h-15 relative z-20 grid shrink-0 grid-cols-[2.75rem_1fr_2.75rem] items-center py-3">
      <div className="justify-self-start">
        <MobileNav groups={NAV_GROUPS} />
      </div>

      {/* Brand centred on phones, left-aligned from laptop up. The mark
          and wordmark are one link home (the dashboard) at every size. */}
      <div className="laptop:items-start laptop:justify-self-start flex flex-col items-center justify-self-center">
        <Link
          to="/"
          aria-label="Life OS — dashboard"
          className="group laptop:justify-start flex items-center justify-center gap-2.5"
        >
          <TriangleMark
            direction="down"
            variant="outline"
            className="text-gold desktop:size-[22px] size-[18px] shrink-0"
          />
          <p className="font-heading text-text group-hover:text-gold-text desktop:text-[23px] text-[19px] leading-tight font-semibold tracking-[0.24em] transition-colors duration-150">
            LIFE OS
          </p>
        </Link>
        <p className="text-text-muted laptop:hidden mt-0.5 text-center text-[13px] leading-tight">
          {formatLongDate(now)}
        </p>
        <p className="text-text-muted laptop:hidden mt-0.5 text-center text-sm">{greeting}.</p>
      </div>

      {/* Neuro avatar: absolute over the header's top-right corner at
          every size. From laptop up the bubble opens left of the wrapper;
          below laptop it drops below the header at full width instead. */}
      <div className="laptop:top-2 laptop:right-5 desktop:top-3 absolute top-1 right-3 z-40">
        <NeuroBubble avatarClassName="size-14 laptop:size-24 desktop:size-28" />
      </div>
    </header>
  )
}
