import { useInfiniteQuery, useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api-client'
import {
  carEntrySchema,
  mileagePointsSchema,
  paginatedCarEntriesSchema,
  stringListSchema,
  vehicleSchema,
  vehiclesSchema,
  vinDecodeSchema,
  type CarEntry,
  type MileagePoints,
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

/** One server page of entries (10 at a time; the table never pulls the
 *  vehicle's whole history). Keys nest under [ENTRIES_KEY, vehicleId]
 *  so create/delete invalidations reach every variant. */
export function useEntriesPageQuery(
  vehicleId: string | undefined,
  limit: number,
  offset: number,
  enabled: boolean,
) {
  return useQuery({
    queryKey: [ENTRIES_KEY, vehicleId ?? '', 'page', limit, offset],
    queryFn: ({ signal }) =>
      apiGet(
        `/api/car/vehicles/${vehicleId}/entries/paged?limit=${limit}&offset=${offset}`,
        paginatedCarEntriesSchema,
        signal,
      ),
    enabled: Boolean(vehicleId) && enabled,
    staleTime: 15_000,
    placeholderData: (previous) => previous,
  })
}

export function useEntriesInfiniteQuery(vehicleId: string | undefined, limit: number, enabled: boolean) {
  return useInfiniteQuery({
    queryKey: [ENTRIES_KEY, vehicleId ?? '', 'infinite', limit],
    initialPageParam: 0,
    queryFn: ({ signal, pageParam }) =>
      apiGet(
        `/api/car/vehicles/${vehicleId}/entries/paged?limit=${limit}&offset=${pageParam}`,
        paginatedCarEntriesSchema,
        signal,
      ),
    getNextPageParam: (lastPage, pages) => {
      const fetched = pages.reduce((count, page) => count + page.items.length, 0)
      return fetched < lastPage.total ? fetched : undefined
    },
    enabled: Boolean(vehicleId) && enabled,
    staleTime: 15_000,
    placeholderData: (previous) => previous,
  })
}

/** Chart series + odometer anchors without shipping every entry row. */
export function useMileagePointsQuery(vehicleId: string | undefined) {
  return useQuery<MileagePoints>({
    queryKey: [ENTRIES_KEY, vehicleId ?? '', 'points'],
    queryFn: ({ signal }) =>
      apiGet(`/api/car/vehicles/${vehicleId}/mileage-points`, mileagePointsSchema, signal),
    enabled: Boolean(vehicleId),
    staleTime: 15_000,
  })
}

/** Current odometer of every vehicle with a planned service, by vehicle id.
 *  Shares its cache with `useMileagePointsQuery`. */
export function useCurrentKmQueries(vehicles: Vehicle[]) {
  const watched = vehicles.filter((vehicle) => vehicle.next_service_km !== null)
  const results = useQueries({
    queries: watched.map(({ id }) => ({
      queryKey: [ENTRIES_KEY, id, 'points'],
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        apiGet(`/api/car/vehicles/${id}/mileage-points`, mileagePointsSchema, signal),
      staleTime: 15_000,
    })),
  })
  return {
    isLoading: results.some((result) => result.isLoading),
    currentKm: Object.fromEntries(
      watched.map(({ id }, index) => [id, results[index].data?.current_km]),
    ),
  }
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
