export type CarSilhouetteKind =
  'sedan' | 'hatchback' | 'suv' | 'coupe' | 'pickup' | 'van' | 'wagon' | 'convertible'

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
