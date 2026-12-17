import { useCallback, useEffect, useRef, useState, type PointerEvent, type ReactNode } from 'react'
import { cn } from '@/lib/utils'

interface SideScrollerProps {
  /** Names the scrollable region for keyboard and screen reader users. */
  label: string
  children: ReactNode
  /** Layout of the panels, e.g. the grid used from md up. */
  className?: string
}

/**
 * Puts its panels side by side in a swipeable row on phones and leaves the
 * layout to `className` from md up. The gold bar above the row shows that
 * there is more to the side and how far along you are: it sits on top, and
 * sticks to the top edge of the PageContainer (-top-5 is its padding), because a native scrollbar would be at the very bottom of
 * tall panels, out of sight. It can be dragged or tapped, and it disappears
 * when everything fits.
 *
 * Panels: `w-[88%] shrink-0 snap-start laptop:w-auto`, so the next one peeks in.
 */
export function SideScroller({ label, children, className }: SideScrollerProps) {
  const scrollerRef = useRef<HTMLDivElement>(null)
  const [view, setView] = useState({ size: 1, start: 0 })
  const scrollable = view.size < 0.995

  const measure = useCallback(() => {
    const scroller = scrollerRef.current
    if (!scroller || scroller.scrollWidth === 0) return
    setView({
      size: scroller.clientWidth / scroller.scrollWidth,
      start: scroller.scrollLeft / scroller.scrollWidth,
    })
  }, [])

  useEffect(() => {
    const scroller = scrollerRef.current
    if (!scroller || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(scroller)
    return () => observer.disconnect()
  }, [measure])

  const scrollToPointer = (event: PointerEvent<HTMLDivElement>) => {
    const scroller = scrollerRef.current
    if (!scroller) return
    const track = event.currentTarget.getBoundingClientRect()
    const centre = (event.clientX - track.left) / track.width
    scroller.scrollLeft = (centre - view.size / 2) * scroller.scrollWidth
  }

  return (
    <div className="min-w-0">
      {scrollable && (
        <div
          aria-hidden="true"
          onPointerDown={(event) => {
            event.currentTarget.setPointerCapture(event.pointerId)
            scrollToPointer(event)
          }}
          onPointerMove={(event) => {
            if (event.currentTarget.hasPointerCapture(event.pointerId)) scrollToPointer(event)
          }}
          className="sticky -top-5 z-10 flex h-6 cursor-pointer touch-none items-start"
        >
          <div className="relative h-1 w-full bg-track">
            <div
              className="absolute inset-y-0 bg-gold"
              style={{ left: `${view.start * 100}%`, width: `${view.size * 100}%` }}
            />
          </div>
        </div>
      )}

      <div
        ref={scrollerRef}
        role="region"
        aria-label={label}
        tabIndex={scrollable ? 0 : undefined}
        onScroll={measure}
        className={cn(
          // Bleeds into the PageContainer padding so card shadows are not cut.
          '-mx-5 flex snap-x snap-mandatory scroll-px-5 [scrollbar-width:none] gap-4 overflow-x-auto overflow-y-hidden overscroll-x-contain px-5 pb-10',
          'laptop:mx-0 laptop:snap-none laptop:overflow-visible laptop:px-0 laptop:pb-0',
          className,
        )}
      >
        {children}
      </div>
    </div>
  )
}
