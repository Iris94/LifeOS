/**
 * Fixed day-phase gradient with two static "aurora" glow blobs.
 * The radial gradients fade to transparent on their own — no filter blur
 * and no transform animation, so repainting stays cheap.
 */
export function DayGradient() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 overflow-hidden"
      style={{
        background: 'linear-gradient(170deg, var(--bg-1) 0%, var(--bg-2) 48%, var(--bg-3) 100%)',
      }}
    >
      <div
        className="absolute -top-40 left-[8%] h-105 w-140 rounded-full opacity-70"
        style={{ background: 'radial-gradient(closest-side, var(--glow-1), transparent)' }}
      />
      <div
        className="absolute right-[4%] bottom-[-12%] h-95 w-115 rounded-full opacity-80"
        style={{ background: 'radial-gradient(closest-side, var(--glow-2), transparent)' }}
      />
    </div>
  )
}
