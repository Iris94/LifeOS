/**
 * Fixed day/night background: a static layered gradient — a gold radial
 * wash spilling from the top-right, a neutral radial wash from the top-left,
 * over the base linear gradient. Static background images (no filter blur,
 * no animation) are painted once; only the 2s theme crossfade repaints.
 */
export function DayGradient() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0"
      style={{
        background:
          'radial-gradient(ellipse 75% 55% at 85% -5%, var(--bg-wash-gold), transparent 70%), radial-gradient(ellipse 65% 50% at 8% 0%, var(--bg-wash-neutral), transparent 70%), linear-gradient(170deg, var(--bg-1) 0%, var(--bg-2) 100%)',
      }}
    />
  )
}
