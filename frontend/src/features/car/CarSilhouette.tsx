import { cn } from '@/lib/utils'

export type CarSilhouetteKind =
  | 'sedan'
  | 'hatchback'
  | 'suv'
  | 'coupe'
  | 'pickup'
  | 'van'
  | 'wagon'
  | 'convertible'

export const CAR_SILHOUETTE_OPTIONS: { key: CarSilhouetteKind; label: string }[] = [
  { key: 'sedan', label: 'Sedan' },
  { key: 'hatchback', label: 'Hatchback' },
  { key: 'suv', label: 'SUV' },
  { key: 'coupe', label: 'Coupe' },
  { key: 'convertible', label: 'Convertible' },
  { key: 'wagon', label: 'Wagon' },
  { key: 'pickup', label: 'Pickup' },
  { key: 'van', label: 'Van' },
]

/** Map free-form body text (catalog/VIN) onto a silhouette kind. */
export function silhouetteFor(bodyType: string | null | undefined): CarSilhouetteKind {
  const text = (bodyType ?? '').toLowerCase()
  if (text.includes('suv') || text.includes('sport utility')) return 'suv'
  if (text.includes('hatchback')) return 'hatchback'
  if (text.includes('convertible')) return 'convertible'
  if (text.includes('pickup')) return 'pickup'
  if (text.includes('van') || text.includes('minivan')) return 'van'
  if (text.includes('wagon')) return 'wagon'
  if (text.includes('coupe')) return 'coupe'
  return 'sedan'
}

const BODIES: Record<CarSilhouetteKind, string> = {
  sedan:
    'M8 70 L16 58 L46 52 L76 30 L128 24 L162 42 L208 48 L244 58 L252 70 L252 76 L220 76 A17 17 0 0 0 186 76 L76 76 A17 17 0 0 0 42 76 L8 76 Z',
  hatchback:
    'M8 70 L18 56 L52 50 L80 28 L142 25 L176 43 L200 47 L226 56 L252 62 L252 76 L220 76 A17 17 0 0 0 186 76 L76 76 A17 17 0 0 0 42 76 L8 76 Z',
  suv: 'M10 74 L14 40 L32 24 L176 22 L206 30 L240 46 L252 60 L252 78 L222 78 A18 18 0 0 0 186 78 L78 78 A18 18 0 0 0 42 78 L10 78 Z',
  coupe:
    'M8 70 L20 60 L58 52 L104 30 L150 30 L190 48 L230 54 L252 64 L252 76 L220 76 A17 17 0 0 0 186 76 L76 76 A17 17 0 0 0 42 76 L8 76 Z',
  convertible:
    'M8 70 L18 58 L54 52 L96 44 L150 44 L196 50 L240 58 L252 68 L252 76 L220 76 A17 17 0 0 0 186 76 L76 76 A17 17 0 0 0 42 76 L8 76 Z',
  wagon:
    'M8 70 L16 58 L46 52 L74 30 L196 28 L228 44 L248 56 L252 70 L252 76 L220 76 A17 17 0 0 0 186 76 L76 76 A17 17 0 0 0 42 76 L8 76 Z',
  pickup:
    'M8 72 L10 52 L92 50 L104 26 L158 27 L176 48 L252 50 L252 76 L220 76 A17 17 0 0 0 186 76 L76 76 A17 17 0 0 0 42 76 L8 76 Z',
  van: 'M10 76 L14 44 L30 24 L168 22 L216 34 L242 52 L252 66 L252 78 L222 78 A18 18 0 0 0 186 78 L78 78 A18 18 0 0 0 42 78 L10 78 Z',
}

const GLASS: Record<CarSilhouetteKind, string> = {
  sedan: 'M84 34 L124 30 L152 44 L92 46 Z M132 30 L154 44 L140 45 Z',
  hatchback: 'M88 32 L138 30 L168 45 L96 47 Z',
  suv: 'M38 30 L104 28 L104 46 L44 47 Z M112 28 L168 27 L192 36 L196 46 L112 46 Z',
  coupe: 'M100 36 L146 36 L178 49 L104 50 Z',
  convertible: 'M108 46 L146 40 L172 50 L110 51 Z',
  wagon: 'M82 34 L190 32 L216 45 L88 46 Z',
  pickup: 'M112 31 L152 32 L166 47 L112 48 Z',
  van: 'M40 30 L100 28 L100 46 L46 47 Z M108 28 L164 27 L204 38 L210 46 L108 46 Z',
}

const WHEELS: Record<CarSilhouetteKind, [number, number]> = {
  sedan: [59, 203],
  hatchback: [59, 203],
  suv: [60, 204],
  coupe: [59, 203],
  convertible: [59, 203],
  wagon: [59, 203],
  pickup: [59, 203],
  van: [60, 204],
}

/**
 * Geometric car silhouette in the accent (gold) theme colour, drawn per
 * body type. Decorative: the vehicle name carries the meaning.
 */
export function CarSilhouette({
  bodyType,
  className,
}: {
  bodyType: string | null | undefined
  className?: string
}) {
  const kind = silhouetteFor(bodyType)
  const [frontWheel, rearWheel] = WHEELS[kind]
  return (
    <svg
      viewBox="0 0 260 96"
      aria-hidden="true"
      className={cn('text-gold h-auto w-full', className)}
    >
      <path d={BODIES[kind]} fill="currentColor" />
      <path d={GLASS[kind]} fill="#000000" opacity={0.28} />
      <circle cx={frontWheel} cy={77} r={13} fill="currentColor" />
      <circle cx={rearWheel} cy={77} r={13} fill="currentColor" />
      <circle cx={frontWheel} cy={77} r={5} fill="#000000" opacity={0.35} />
      <circle cx={rearWheel} cy={77} r={5} fill="#000000" opacity={0.35} />
    </svg>
  )
}
