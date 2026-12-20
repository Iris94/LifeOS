import { AgentAvatar } from '@/components/agent/AgentAvatar'
import {
  agentCardStyle,
  agentColorValue,
  type AgentColor,
} from '@/components/agent/agentAppearance'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { cn } from '@/lib/utils'

interface AgentThinkingCardProps {
  /** Display name of the agent this card speaks for (or the idle owner). */
  agentName: string
  /** Assignable colour key; Neuro always uses gold, never a key. */
  colorKey?: AgentColor | null
  /** True when the card belongs to Neuro (gold wash). */
  isNeuro?: boolean
  /** Live phase label ("Contacting Herald", "Applying: …", "Idle"). */
  label: string
  /** Delegated agent's summary text, shown when it has handed back. */
  summary?: string | null
  /** Working agents spin the loader; the idle card rests static. */
  active?: boolean
  className?: string
}

/**
 * Reusable "agent is working" card: the agent's avatar in its colour
 * wash, its name, the live phase from the chat stream, and — once a
 * delegated agent hands back — the summary Neuro is about to answer
 * with. Shown in the thread while a turn runs and mirrored in the
 * agents panel, which rests in the same card shape when idle.
 */
export function AgentThinkingCard({
  agentName,
  colorKey = null,
  isNeuro = false,
  label,
  summary,
  active = false,
  className,
}: AgentThinkingCardProps) {
  const color = isNeuro ? 'var(--gold)' : agentColorValue(colorKey)

  return (
    <div
      className={cn(
        'rounded-chat border-edge bg-surface-card text-text shadow-highlight border px-3.5 py-3',
        className,
      )}
      style={agentCardStyle(colorKey, isNeuro)}
    >
      <div className="flex items-center gap-2.5">
        <span
          aria-hidden="true"
          className="rounded-full p-0.5"
          style={
            color
              ? { backgroundColor: `color-mix(in srgb, ${color} 28%, transparent)` }
              : undefined
          }
        >
          <AgentAvatar size={36} state={active ? 'thinking' : 'idle'} />
        </span>
        <span
          className={cn('min-w-0 truncate text-sm font-semibold', isNeuro && 'text-gold-text')}
          style={!isNeuro && color ? { color } : undefined}
        >
          {agentName}
        </span>
        <span
          aria-hidden="true"
          className="ml-auto size-2 shrink-0 rounded-full"
          style={{ backgroundColor: color ?? 'var(--gold)' }}
        />
      </div>

      {active ? (
        <CoreLoader variant="inline" size={30} label={label} className="mt-1.5" />
      ) : (
        <p className="text-text-muted mt-1.5 text-[11px] leading-snug">{label}</p>
      )}

      {summary && (
        <p className="text-text-muted mt-2 line-clamp-4 text-xs leading-snug whitespace-pre-line">
          {summary}
        </p>
      )}
    </div>
  )
}
