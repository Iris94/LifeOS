import { cn } from '@/lib/utils'

interface CoreLoaderProps {
  /** Says what is being waited for; also what screen readers announce. */
  label: string
  size?: number
  /**
   * `overlay` covers the nearest positioned parent (a card, a form),
   * `inline` puts the mark and the label in one row.
   */
  variant?: 'overlay' | 'inline'
  className?: string
}

/** Hexagon corners, clockwise from the top; every side is 24 units long. */
const NODES = [
  [46, 22],
  [66.8, 34],
  [66.8, 58],
  [46, 70],
  [25.2, 58],
  [25.2, 34],
] as const

const HEXAGON_POINTS = NODES.map((node) => node.join(',')).join(' ')
const CYCLE_SECONDS = 1.8

/**
 * The one loader for anything we wait on: a signal runs around the agent's
 * hexagon and lights the nodes it passes. Same 92 unit geometry as
 * AgentAvatar. Static under prefers-reduced-motion (see styles/index.css).
 */
export function CoreLoader({ label, size = 72, variant = 'overlay', className }: CoreLoaderProps) {
  return (
    <div
      role="status"
      className={cn(
        'flex items-center',
        variant === 'overlay'
          ? 'absolute inset-0 z-10 flex-col justify-center gap-3 rounded-[inherit] bg-(image:--surface-wrap) backdrop-blur-[6px]'
          : 'gap-3',
        className,
      )}
    >
      <svg viewBox="0 0 92 92" width={size} height={size} aria-hidden="true" className="shrink-0">
        <g className="ai-core-ring ai-core-ring-outer">
          <circle
            cx={46}
            cy={46}
            r={38}
            fill="none"
            stroke="var(--text-muted)"
            strokeWidth={1}
            strokeDasharray="3 5"
            opacity={0.5}
          />
        </g>
        <polygon points={HEXAGON_POINTS} fill="none" stroke="var(--track)" strokeWidth={2} />
        <polygon
          className="core-loader-signal"
          points={HEXAGON_POINTS}
          pathLength={144}
          fill="none"
          stroke="var(--gold)"
          strokeWidth={2.5}
        />
        {NODES.map(([x, y], index) => (
          <circle
            key={index}
            className="core-loader-node"
            cx={x}
            cy={y}
            r={3.5}
            fill="var(--gold)"
            style={{ animationDelay: `${(index / NODES.length - 1) * CYCLE_SECONDS}s` }}
          />
        ))}
      </svg>
      <span className="section-label">{label}</span>
    </div>
  )
}
