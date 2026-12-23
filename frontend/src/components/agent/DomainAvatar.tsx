import {
  Bot,
  CalendarDays,
  CarFront,
  Crosshair,
  Dumbbell,
  FolderGit2,
  Target,
  Wallet,
  type LucideIcon,
} from 'lucide-react'

import { cn } from '@/lib/utils'

/** Domain keys (backend `core/domains.py`) to the icons the sidebar uses. */
const DOMAIN_ICONS: Record<string, LucideIcon> = {
  body: Dumbbell,
  finances: Wallet,
  car: CarFront,
  goals: Target,
  schedule: CalendarDays,
  projects: FolderGit2,
  hunt: Crosshair,
}

interface DomainAvatarProps {
  /** The agent's domain key; unknown or empty shows a generic agent icon. */
  domain?: string | null
  /** The agent's identity colour (a `--tag-*` value); null is the anchor. */
  color?: string | null
  /** Edge length in rem. */
  size?: number
  className?: string
}

/**
 * A worker agent's avatar: a solid hexagon in the agent's identity colour
 * with its domain's icon in the middle. Neuro never uses it — he keeps
 * `AgentAvatar`.
 */
export function DomainAvatar({ domain, color, size = 2.5, className }: DomainAvatarProps) {
  const Icon = (domain && DOMAIN_ICONS[domain]) || Bot
  const ring = color ?? 'var(--btn-2)'
  return (
    <span
      aria-hidden="true"
      className={cn('relative flex shrink-0 items-center justify-center', className)}
      style={{ width: `${size * 1.3}rem`, height: `${size * 1.3}rem` }}
    >
      {/* A dashed ring in the agent's colour turns slowly around the hexagon,
          like Neuro's outer ring (stops under prefers-reduced-motion). */}
      <svg viewBox="0 0 40 40" className="absolute inset-0 size-full">
        <circle
          className="ai-core-ring ai-core-ring-outer"
          cx={20}
          cy={20}
          r={18.5}
          fill="none"
          stroke={ring}
          strokeWidth={1.5}
          strokeDasharray="6 4"
        />
      </svg>
      <span
        className={cn(
          'bg-btn-2 text-on-tag flex items-center justify-center [clip-path:polygon(50%_0,93%_25%,93%_75%,50%_100%,7%_75%,7%_25%)]',
          !color && 'text-on-btn-2',
        )}
        style={{
          width: `${size}rem`,
          height: `${size}rem`,
          ...(color ? { backgroundColor: color } : {}),
        }}
      >
        <Icon style={{ width: `${size * 0.42}rem`, height: `${size * 0.42}rem` }} strokeWidth={2} />
      </span>
    </span>
  )
}
