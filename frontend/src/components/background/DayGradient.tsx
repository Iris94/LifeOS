/**
 * Fixed day/night background: the layered --bg gradient token (static
 * radial gold/neutral washes over the base linear gradient). Static
 * background images (no filter blur, no animation) are painted once;
 * only the 2s theme crossfade repaints.
 */
export function DayGradient() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0"
      style={{ background: 'var(--bg)' }}
    />
  )
}
