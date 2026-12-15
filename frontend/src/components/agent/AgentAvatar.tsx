import { cn } from '@/lib/utils'

export type AgentAvatarState = 'idle' | 'thinking' | 'speaking'

interface AgentAvatarProps {
  state?: AgentAvatarState
  size?: number
  className?: string
}

/** Neuro avatar: inline SVG head in a rounded square with a token gradient. */
export function AgentAvatar({ state = 'idle', size = 84, className }: AgentAvatarProps) {
  return (
    <div
      role="img"
      aria-label="Neuro"
      className={cn(
        'relative flex shrink-0 items-center justify-center overflow-hidden rounded-[22px] border border-(--glass-border)',
        className,
      )}
      style={{
        width: size,
        height: size,
        background:
          'linear-gradient(140deg, var(--glass-bg-strong), var(--glass-bg)), radial-gradient(circle at 30% 20%, var(--glow-1), transparent 65%)',
      }}
    >
      <svg viewBox="0 0 84 84" width={size} height={size} aria-hidden="true" className="block">
        {/* Head outline */}
        <path
          d="M42 12c11 0 19 8.4 19 20 0 8.9-4.4 15.4-10.4 19.1-2.6 1.6-5.6 2.5-8.6 2.5s-6-.9-8.6-2.5C27.4 47.4 23 40.9 23 32c0-11.6 8-20 19-20Z"
          fill="none"
          stroke="var(--accent-2)"
          strokeWidth="2.4"
          strokeLinejoin="round"
        />
        {/* Neck / shoulders */}
        <path
          d="M30 68c3.2-4.6 7.2-7 12-7s8.8 2.4 12 7"
          fill="none"
          stroke="var(--accent-2)"
          strokeWidth="2.4"
          strokeLinecap="round"
        />
        {/* Eyes */}
        <circle cx="34.5" cy="34" r="2.2" fill="var(--net-node)" />
        <circle cx="49.5" cy="34" r="2.2" fill="var(--net-node)" />
        {/* Neural lines inside the head */}
        <g
          className={state === 'speaking' ? 'animate-pulse' : undefined}
          stroke="var(--accent)"
          strokeWidth="1.4"
        >
          <path d="M33 44l9-5 8 4" fill="none" />
          <path d="M42 39v8" fill="none" />
          <circle cx="33" cy="44" r="1.8" fill="var(--accent)" stroke="none" />
          <circle cx="42" cy="39" r="1.8" fill="var(--accent)" stroke="none" />
          <circle cx="50" cy="43" r="1.8" fill="var(--accent)" stroke="none" />
          <circle cx="42" cy="47" r="1.8" fill="var(--accent)" stroke="none" />
        </g>
      </svg>
      <span
        aria-hidden="true"
        className={cn(
          'absolute right-2 bottom-2 size-3 rounded-full border-2 border-(--bg-2)',
          state === 'thinking' ? 'animate-pulse bg-(--accent)' : 'bg-(--accent-2)',
        )}
      />
    </div>
  )
}
