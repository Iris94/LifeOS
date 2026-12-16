import { useEffect, useState } from 'react'
import { Clock } from 'lucide-react'
import { formatLongDate, formatShortDate, formatTimeWithSeconds } from '@/lib/format'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'

interface SidebarClockProps {
  collapsed?: boolean
}

/**
 * Live clock pinned to the bottom of the sidebar. Ticks once per second,
 * aligned to the wall-clock second so the displayed time never drifts a
 * second behind, and refreshes immediately when the tab becomes visible
 * again (timers are throttled while hidden).
 */
export function SidebarClock({ collapsed = false }: SidebarClockProps) {
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    let timer: number | undefined
    const refresh = () => setNow(new Date())
    const schedule = () => {
      timer = window.setTimeout(
        () => {
          refresh()
          schedule()
        },
        1000 - (Date.now() % 1000),
      )
    }
    schedule()
    document.addEventListener('visibilitychange', refresh)
    return () => {
      if (timer !== undefined) window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [])

  const time = formatTimeWithSeconds(now)
  const fullLabel = `${formatLongDate(now)} · ${time}`

  if (collapsed) {
    const [hours, minutes] = time.split(':')
    return (
      <Tooltip delayDuration={0}>
        <TooltipTrigger asChild>
          <div className="flex flex-col items-center gap-1">
            <Clock className="size-4 text-(--gold-text)" aria-hidden="true" />
            <time
              dateTime={now.toISOString()}
              aria-label={fullLabel}
              className="text-center font-heading text-[13px] leading-tight font-semibold text-(--text) tabular-nums"
            >
              <span className="block">{hours}</span>
              <span className="block">{minutes}</span>
            </time>
          </div>
        </TooltipTrigger>
        <TooltipContent side="right">{fullLabel}</TooltipContent>
      </Tooltip>
    )
  }

  return (
    <div className="min-w-0 text-right whitespace-nowrap">
      <time
        dateTime={now.toISOString()}
        aria-label={fullLabel}
        className="block font-heading text-[18px] leading-tight font-semibold text-(--text) tabular-nums min-[150rem]:text-[22px]"
      >
        {time}
      </time>
      {/* The long date only fits the sidebar at its full width. */}
      <p className="text-xs leading-snug text-(--text-muted)">
        <span className="min-[150rem]:hidden">{formatShortDate(now)}</span>
        <span className="hidden min-[150rem]:inline">{formatLongDate(now)}</span>
      </p>
    </div>
  )
}
