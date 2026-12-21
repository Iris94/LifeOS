import { z } from 'zod'

export const vehicleSchema = z.object({
  id: z.string(),
  make: z.string(),
  model: z.string(),
  year: z.number().nullable(),
  body_type: z.string().nullable(),
  engine: z.string().nullable(),
  fuel_type: z.string().nullable(),
  transmission: z.string().nullable(),
  drivetrain: z.string().nullable(),
  vin: z.string().nullable(),
  plates: z.string().nullable(),
  purchase_date: z.string().nullable(),
  registration_expires: z.string().nullable(),
  initial_mileage_km: z.number().nullable(),
  next_service_km: z.number().nullable().default(null),
  created_at: z.string(),
  updated_at: z.string(),
})

export type Vehicle = z.infer<typeof vehicleSchema>
export const vehiclesSchema = z.array(vehicleSchema)

export const entryKindSchema = z.enum(['mileage', 'note', 'service'])

export const carEntrySchema = z.object({
  id: z.string(),
  vehicle_id: z.string(),
  kind: entryKindSchema,
  mileage_km: z.number().nullable(),
  text: z.string(),
  occurred_on: z.string(),
  clarification: z
    .object({ agent_slug: z.string(), question: z.string(), title: z.string() })
    .nullable()
    .default(null),
  created_at: z.string(),
  updated_at: z.string(),
})

export type CarEntry = z.infer<typeof carEntrySchema>
export const carEntriesSchema = z.array(carEntrySchema)

export const paginatedCarEntriesSchema = z.object({
  items: z.array(carEntrySchema),
  total: z.number(),
})
export type PaginatedCarEntries = z.infer<typeof paginatedCarEntriesSchema>

export const mileagePointsSchema = z.object({
  points: z.array(z.object({ date: z.string(), km: z.number() })),
  current_km: z.number().nullable().default(null),
  last_big_service_km: z.number().nullable().default(null),
})
export type MileagePoints = z.infer<typeof mileagePointsSchema>

export const vehicleBodySchema = z.object({
  make: z.string().min(1),
  model: z.string().min(1),
  year: z.number().nullable().optional(),
  body_type: z.string().nullable().optional(),
  engine: z.string().nullable().optional(),
  fuel_type: z.string().nullable().optional(),
  transmission: z.string().nullable().optional(),
  drivetrain: z.string().nullable().optional(),
  vin: z.string().nullable().optional(),
  plates: z.string().nullable().optional(),
  purchase_date: z.string().nullable().optional(),
  registration_expires: z.string().nullable().optional(),
  initial_mileage_km: z.number().nullable().optional(),
  next_service_km: z.number().nullable().optional(),
})

export type VehicleBody = z.infer<typeof vehicleBodySchema>

export const stringListSchema = z.array(z.string())

export const vinDecodeSchema = z.object({
  vin: z.string(),
  make: z.string().nullable(),
  model: z.string().nullable(),
  year: z.number().nullable(),
  body_type: z.string().nullable(),
  engine: z.string().nullable(),
  fuel_type: z.string().nullable(),
  transmission: z.string().nullable(),
  drivetrain: z.string().nullable(),
})

export type VinDecode = z.infer<typeof vinDecodeSchema>
