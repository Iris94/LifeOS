import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api-client'
import {
  carEntrySchema,
  carEntriesSchema,
  stringListSchema,
  vehicleSchema,
  vehiclesSchema,
  vinDecodeSchema,
  type CarEntry,
  type Vehicle,
  type VehicleBody,
} from './schemas'

export const VEHICLES_KEY = 'car-vehicles'
export const ENTRIES_KEY = 'car-entries'

export function useVehiclesQuery() {
  return useQuery<Vehicle[]>({
    queryKey: [VEHICLES_KEY],
    queryFn: ({ signal }) => apiGet('/api/car/vehicles', vehiclesSchema, signal),
    staleTime: 30_000,
  })
}

export function useEntriesQuery(vehicleId: string | undefined) {
  return useQuery<CarEntry[]>({
    queryKey: [ENTRIES_KEY, vehicleId ?? ''],
    queryFn: ({ signal }) =>
      apiGet(`/api/car/vehicles/${vehicleId}/entries`, carEntriesSchema, signal),
    enabled: Boolean(vehicleId),
    staleTime: 15_000,
  })
}

function useInvalidateCar() {
  const queryClient = useQueryClient()
  return (vehicleId?: string) => {
    void queryClient.invalidateQueries({ queryKey: [VEHICLES_KEY] })
    if (vehicleId) void queryClient.invalidateQueries({ queryKey: [ENTRIES_KEY, vehicleId] })
    else void queryClient.invalidateQueries({ queryKey: [ENTRIES_KEY] })
  }
}

export function useCreateVehicleMutation() {
  const invalidate = useInvalidateCar()
  return useMutation<Vehicle, Error, VehicleBody>({
    mutationFn: (body) => apiPost('/api/car/vehicles', body, vehicleSchema),
    onSuccess: () => invalidate(),
  })
}

export function useUpdateVehicleMutation() {
  const invalidate = useInvalidateCar()
  return useMutation<Vehicle, Error, { id: string; body: Partial<VehicleBody> }>({
    mutationFn: ({ id, body }) => apiPatch(`/api/car/vehicles/${id}`, body, vehicleSchema),
    onSuccess: (_data, variables) => invalidate(variables.id),
  })
}

export function useDeleteVehicleMutation() {
  const invalidate = useInvalidateCar()
  return useMutation<void, Error, string>({
    mutationFn: (id) => apiDelete(`/api/car/vehicles/${id}`),
    onSuccess: () => invalidate(),
  })
}

export function useCreateEntryMutation() {
  const invalidate = useInvalidateCar()
  return useMutation<
    CarEntry,
    Error,
    {
      vehicleId: string
      kind: 'mileage' | 'note' | 'service'
      mileage_km?: number | null
      text: string
      occurred_on: string
    }
  >({
    mutationFn: ({ vehicleId, ...body }) =>
      apiPost(`/api/car/vehicles/${vehicleId}/entries`, body, carEntrySchema),
    onSuccess: (_data, variables) => invalidate(variables.vehicleId),
  })
}

export function useDeleteEntryMutation() {
  const invalidate = useInvalidateCar()
  return useMutation<void, Error, { vehicleId: string; id: string }>({
    mutationFn: ({ id }) => apiDelete(`/api/car/entries/${id}`),
    onSuccess: (_data, variables) => invalidate(variables.vehicleId),
  })
}

export function useMakesQuery() {
  return useQuery<string[]>({
    queryKey: ['car-makes'],
    queryFn: ({ signal }) => apiGet('/api/car/catalog/makes', stringListSchema, signal),
    staleTime: 60 * 60_000,
  })
}

export function useModelsQuery(make: string) {
  return useQuery<string[]>({
    queryKey: ['car-models', make],
    queryFn: ({ signal }) =>
      apiGet(`/api/car/catalog/models?make=${encodeURIComponent(make)}`, stringListSchema, signal),
    enabled: make.trim().length >= 2,
    staleTime: 60 * 60_000,
  })
}

export function useVinDecodeQuery(vin: string) {
  const cleaned = vin.trim().toUpperCase()
  return useQuery({
    queryKey: ['car-vin', cleaned],
    queryFn: ({ signal }) =>
      apiGet(`/api/car/catalog/vin/${encodeURIComponent(cleaned)}`, vinDecodeSchema, signal),
    enabled: cleaned.length === 17,
    staleTime: 60 * 60_000,
  })
}
