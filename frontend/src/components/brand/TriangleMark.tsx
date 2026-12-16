type Direction = 'right' | 'down' | 'left' | 'up';

const ROTATION: Record<Direction, string> = {
  right: 'rotate-0',
  down: 'rotate-90',
  left: 'rotate-180',
  up: '-rotate-90',
};

interface TriangleMarkProps {
  direction?: Direction;
  variant?: 'solid' | 'outline';
  size?: number;
  className?: string;
  title?: string;
}

/**
 * The Life OS triangle motif in one component: the base shape points right,
 * direction is a (static) rotation, colour comes from currentColor so it
 * follows theme and state automatically. Used by the logo (down/outline),
 * the active nav item (left/solid) and the chat send button (right/solid).
 */
export function TriangleMark({
  direction = 'right',
  variant = 'solid',
  size = 10,
  className,
  title,
}: TriangleMarkProps) {
  return (
    <svg
      viewBox="0 0 16 16"
      width={size}
      height={size}
      className={className ? `${ROTATION[direction]} ${className}` : ROTATION[direction]}
      style={{ transformOrigin: 'center' }}
      role={title ? 'img' : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      focusable={false}
    >
      {title ? <title>{title}</title> : null}
      {variant === 'solid' ? (
        <path d="M2 1 L15 8 L2 15 Z" fill="currentColor" />
      ) : (
        <path
          d="M2.5 2 L14 8 L2.5 14 Z"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.6}
          strokeLinejoin="miter"
        />
      )}
    </svg>
  )
}
