import { paletteValue, type PaletteKey } from '@/components/widgets/palette'
import { cn } from '@/lib/utils'
import { projectInitials } from './display'

/**
 * A project's own sign: its initials on a plate in its colour. Agents wear
 * the hexagon and workouts the coloured facet, so the three never mix.
 */
export function ProjectMark({
  title,
  color,
  large = false,
  className,
}: {
  title: string
  color: PaletteKey | null
  large?: boolean
  className?: string
}) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        'font-heading cut-sm text-on-tag flex shrink-0 items-center justify-center font-bold',
        large ? 'size-14 text-2xl' : 'size-11 text-xl',
        className,
      )}
      style={{ backgroundColor: paletteValue(color ?? 'slate') }}
    >
      {projectInitials(title)}
    </span>
  )
}
