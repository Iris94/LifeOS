import { Clock, Moon, Sun } from 'lucide-react'
import { useSearchParams } from 'react-router'
import { Button } from '@/components/ui/button'
import { isDayPhase } from '@/hooks/useDayPhase'
import { cn } from '@/lib/utils'
import { useUiStore, type DayPhase } from '@/stores/ui-store'

interface PhaseOption {
  value: DayPhase | null
  label: string
  icon: typeof Sun
}

const PHASE_OPTIONS: PhaseOption[] = [
  { value: null, label: 'Auto', icon: Clock },
  { value: 'day', label: 'Day', icon: Sun },
  { value: 'night', label: 'Night', icon: Moon },
]

/**
 * Theme switcher: a label and three standard buttons in one floating pill.
 * Picking a value writes the persisted phase override and clears any
 * `?phase=` URL parameter so the switcher always wins while used here.
 */
export function ThemeToggle({ className }: { className?: string }) {
  const [searchParams, setSearchParams] = useSearchParams()
  const phaseOverride = useUiStore((state) => state.phaseOverride)
  const setPhaseOverride = useUiStore((state) => state.setPhaseOverride)

  const rawUrlPhase = searchParams.get('phase')
  const urlPhase = isDayPhase(rawUrlPhase) ? rawUrlPhase : null
  const validOverride = isDayPhase(phaseOverride) ? phaseOverride : null
  const mode: DayPhase | null = urlPhase ?? validOverride

  const selectPhase = (value: DayPhase | null) => {
    setPhaseOverride(value)
    if (searchParams.has('phase')) {
      const next = new URLSearchParams(searchParams)
      next.delete('phase')
      setSearchParams(next, { replace: true })
    }
  }

  return (
    <div className={cn('shrink-0', className)}>
      <h2 id="theme-switcher-label" className="section-label flex h-10 items-center">
        THEME SWITCHER
      </h2>
      <div
        role="group"
        aria-labelledby="theme-switcher-label"
        className="mt-2 flex w-fit gap-1 rounded-full bg-(image:--surface-pop) px-3 py-1.5 shadow-[var(--highlight),var(--shadow-card)]"
      >
        {PHASE_OPTIONS.map(({ value, label, icon: Icon }) => {
          const pressed = mode === value
          return (
            <Button
              key={label}
              type="button"
              size="chip"
              variant={pressed ? 'primary' : 'ghost'}
              aria-pressed={pressed}
              onClick={() => selectPhase(value)}
              className="w-20 px-0"
            >
              <Icon aria-hidden="true" />
              {label}
            </Button>
          )
        })}
      </div>
    </div>
  )
}
