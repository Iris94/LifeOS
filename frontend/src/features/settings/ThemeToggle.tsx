import { Clock, Moon, Sun } from 'lucide-react'
import { useSearchParams } from 'react-router'
import { SegmentedPill, type SegmentedOption } from '@/components/ui/segmented-pill'
import { isDayPhase } from '@/hooks/useDayPhase'
import { cn } from '@/lib/utils'
import { useUiStore, type DayPhase } from '@/stores/ui-store'

type PhaseChoice = DayPhase | 'auto'

const PHASE_OPTIONS: SegmentedOption<PhaseChoice>[] = [
  { value: 'auto', label: 'Auto', icon: Clock },
  { value: 'day', label: 'Day', icon: Sun },
  { value: 'night', label: 'Night', icon: Moon },
]

/**
 * Theme switcher: a label and the floating SegmentedPill (Auto/Day/Night).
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
  const mode: PhaseChoice = urlPhase ?? validOverride ?? 'auto'

  const selectPhase = (choice: PhaseChoice) => {
    setPhaseOverride(choice === 'auto' ? null : choice)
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
      <SegmentedPill
        options={PHASE_OPTIONS}
        value={mode}
        onChange={selectPhase}
        ariaLabelledBy="theme-switcher-label"
        className="mt-2 w-72 max-w-full"
      />
    </div>
  )
}
