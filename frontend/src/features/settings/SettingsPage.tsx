import { Clock, Moon, Sun } from 'lucide-react'
import { useSearchParams } from 'react-router'
import { Button } from '@/components/ui/button'
import { PageContainer } from '@/components/layout/PageContainer'
import { isDayPhase } from '@/hooks/useDayPhase'
import { useUiStore, type DayPhase } from '@/stores/ui-store'
import { cn } from '@/lib/utils'
import { AddProviderDialog } from './AddProviderDialog'
import { AgentsPanel } from './AgentsPanel'
import { ProvidersPanel } from './ProvidersPanel'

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
 * Compact theme toggle for the Settings top bar. Picking a value writes
 * the persisted phase override and clears any `?phase=` URL parameter so
 * the toggle always wins while used here.
 */
function ThemeToggle({ className }: { className?: string }) {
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
    <div
      role="group"
      aria-label="Theme phase"
      className={cn(
        'flex shrink-0 gap-1 rounded-(--radius-nav) border border-(--glass-border) bg-(--glass-bg-strong) p-1',
        className,
      )}
    >
      {PHASE_OPTIONS.map((option) => {
        const Icon = option.icon
        const pressed = mode === option.value
        return (
          <Button
            key={option.label}
            type="button"
            size="sm"
            variant={pressed ? 'primary' : 'ghost'}
            aria-pressed={pressed}
            onClick={() => selectPhase(option.value)}
            className={cn(pressed && 'pointer-events-none', 'h-9 min-h-9 px-3')}
          >
            <Icon aria-hidden="true" />
            {option.label}
          </Button>
        )
      })}
    </div>
  )
}

/**
 * Settings route. No big page <h1> (permanent rule: the active sidebar
 * item already shows where the user is) — the content lives in the
 * shared PageContainer with mono section labels instead.
 */
export function SettingsPage() {
  return (
    <PageContainer>
      <div className="flex items-center gap-3">
        <h2 className="font-mono text-[11px] font-semibold tracking-[0.18em] text-(--text-muted)">
          AI PROVIDERS
        </h2>
        <AddProviderDialog />
        <ThemeToggle className="ml-auto" />
      </div>

      <ProvidersPanel />
      <AgentsPanel />
    </PageContainer>
  )
}
