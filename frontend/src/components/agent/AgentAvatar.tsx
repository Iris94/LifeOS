import { cn } from '@/lib/utils'

export type AgentAvatarState = 'idle' | 'thinking' | 'speaking'

interface AgentAvatarProps {
  state?: AgentAvatarState
  size?: number
  className?: string
}

const CENTER = 46

/** Radial tick marks around the outer ring (12 divisions, tactical HUD style). */
const RING_TICKS = Array.from({ length: 12 }, (_, index) => {
  const angle = (index * Math.PI) / 6
  const cos = Math.cos(angle)
  const sin = Math.sin(angle)
  return {
    key: index,
    x1: CENTER + cos * 41,
    y1: CENTER + sin * 41,
    x2: CENTER + cos * 44.5,
    y2: CENTER + sin * 44.5,
  }
})

const HEXAGON_POINTS = '46,22 66.8,34 66.8,58 46,70 25.2,58 25.2,34'

/** Five equalizer bars inside the hexagon: x start, animation duration/delay. */
const BARS = [
  { x: 30, duration: 1.05, delay: 0 },
  { x: 37, duration: 0.85, delay: -0.3 },
  { x: 44, duration: 1.25, delay: -0.55 },
  { x: 51, duration: 0.95, delay: -0.2 },
  { x: 58, duration: 1.15, delay: -0.7 },
]

/**
 * Neuro's geometric AI core: a slowly counter-rotating HUD ring assembly
 * around a hexagon, with a five-bar equalizer at its centre. The bars
 * animate only while speaking; in idle they rest as a low line. All motion
 * stops under prefers-reduced-motion (see styles/index.css).
 */
export function AgentAvatar({ state = 'idle', size = 92, className }: AgentAvatarProps) {
  const barsActive = state === 'speaking'

  return (
    <svg
      viewBox="0 0 92 92"
      width={size}
      height={size}
      role="img"
      aria-label="Neuro"
      className={cn('shrink-0', className)}
      style={{
        filter: barsActive ? 'drop-shadow(0 0 10px var(--gold))' : 'none',
        transition: 'filter 300ms ease',
      }}
    >
      {/* Outer ring: dashed circle + tick marks, clockwise 24s */}
      <g className="ai-core-ring ai-core-ring-outer">
        <circle
          cx={CENTER}
          cy={CENTER}
          r={37}
          fill="none"
          stroke="var(--avatar-ring)"
          strokeWidth={1}
          strokeDasharray="3 5"
        />
        {RING_TICKS.map((tick) => (
          <line
            key={tick.key}
            x1={tick.x1}
            y1={tick.y1}
            x2={tick.x2}
            y2={tick.y2}
            stroke="var(--gold-700)"
            strokeWidth={1.2}
          />
        ))}
      </g>

      {/* Middle ring: dashed bronze (gold-700) arcs, counter-clockwise 16s */}
      <g className="ai-core-ring ai-core-ring-inner">
        <circle
          cx={CENTER}
          cy={CENTER}
          r={29}
          fill="none"
          stroke="var(--gold-700)"
          strokeWidth={2}
          strokeDasharray="16 9"
        />
      </g>

      {/* Inner frame: sharp hexagon */}
      <polygon
        points={HEXAGON_POINTS}
        fill="none"
        stroke="var(--gold)"
        strokeWidth={1.5}
        strokeLinejoin="miter"
      />

      {/* Centre equalizer: five bars anchored on a common baseline (y=56) */}
      <line x1={28} y1={56} x2={64} y2={56} stroke="var(--gold-700)" strokeWidth={1} />
      {BARS.map((bar) => (
        <rect
          key={bar.x}
          className={cn('ai-core-bar', barsActive && 'ai-core-bar-active')}
          x={bar.x}
          y={barsActive ? 36 : 50}
          width={4}
          height={barsActive ? 20 : 6}
          rx={1}
          fill={bar.x === 44 ? 'var(--gold-100)' : 'var(--gold-300)'}
          style={{ animationDuration: `${bar.duration}s`, animationDelay: `${bar.delay}s` }}
        />
      ))}
    </svg>
  )
}
