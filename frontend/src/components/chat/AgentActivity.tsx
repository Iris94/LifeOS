import { AgentAvatar } from '@/components/agent/AgentAvatar'
import { DomainAvatar } from '@/components/agent/DomainAvatar'
import { identityText } from '@/components/widgets/facet'
import { cn } from '@/lib/utils'

interface AgentActivityProps {
  /** Display name of the agent that is working. */
  agentName: string
  /** The agent's identity colour; Neuro always uses gold. */
  color?: string | null
  /** The agent's domain key, for its avatar icon. */
  domain?: string | null
  isNeuro?: boolean
  /** Live phase label ("Contacting Herald", "Applying: …"). */
  label: string
  /** Delegated agent's summary text, once it has handed back. */
  summary?: string | null
  className?: string
}

/**
 * The chat's "agent is working" strip — deliberately not a card: a flat
 * band with a 3px edge in the agent's colour, its avatar, the live phase
 * in small caps and a bar sweeping along its foot. Shown in the thread for
 * Neuro and at the foot of the agents panel for the worker that runs.
 */
export function AgentActivity({
  agentName,
  color = null,
  domain = null,
  isNeuro = false,
  label,
  summary,
  className,
}: AgentActivityProps) {
  const tone = isNeuro ? 'var(--gold)' : (color ?? 'var(--btn-2)')

  return (
    <div
      role="status"
      className={cn(
        'bg-facet-base relative shrink-0 overflow-hidden border-l-[3px] px-3 py-2.5',
        className,
      )}
      style={{ borderLeftColor: tone }}
    >
      <div className="flex items-center gap-3">
        {isNeuro ? (
          <AgentAvatar size={34} state="thinking" />
        ) : (
          <DomainAvatar domain={domain} color={color} size={2.125} />
        )}
        <div className="min-w-0">
          <span
            className="block truncate text-xs font-semibold"
            style={{ color: isNeuro ? 'var(--gold-text)' : identityText(tone) }}
          >
            {agentName}
          </span>
          <span className="font-heading text-text block truncate text-[11px] tracking-[0.16em] uppercase">
            {label}
          </span>
        </div>
      </div>

      {summary && (
        <p className="text-text-muted mt-2 line-clamp-4 text-xs leading-snug whitespace-pre-line">
          {summary}
        </p>
      )}

      <span aria-hidden="true" className="absolute inset-x-0 bottom-0 h-0.5 overflow-hidden">
        <span className="activity-sweep block h-full w-2/5" style={{ backgroundColor: tone }} />
      </span>
    </div>
  )
}
