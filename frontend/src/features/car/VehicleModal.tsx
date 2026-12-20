import { useEffect, useState, type FormEvent } from 'react'

import { InlineError } from '@/components/feedback/InlineError'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import {
  useCreateVehicleMutation,
  useMakesQuery,
  useModelsQuery,
  useUpdateVehicleMutation,
  useVinDecodeQuery,
} from './api'
import { CAR_SILHOUETTE_OPTIONS } from './CarSilhouette'
import type { Vehicle, VehicleBody } from './schemas'

interface VehicleModalProps {
  vehicle?: Vehicle
  onClose?: () => void
  onDirtyChange?: (dirty: boolean) => void
  onPendingChange?: (pending: boolean) => void
  onValidityChange?: (valid: boolean) => void
}

function toBody(form: ReturnType<typeof initialForm>): VehicleBody {
  const numberOrNull = (value: string) => {
    const parsed = Number.parseInt(value, 10)
    return Number.isFinite(parsed) && value.trim() !== '' ? parsed : null
  }
  const textOrNull = (value: string) => value.trim() || null
  return {
    make: form.make.trim(),
    model: form.model.trim(),
    year: numberOrNull(form.year),
    body_type: textOrNull(form.body_type),
    engine: textOrNull(form.engine),
    fuel_type: textOrNull(form.fuel_type),
    transmission: textOrNull(form.transmission),
    drivetrain: textOrNull(form.drivetrain),
    vin: textOrNull(form.vin.toUpperCase()),
    plates: textOrNull(form.plates),
    purchase_date: textOrNull(form.purchase_date),
    registration_expires: textOrNull(form.registration_expires),
    initial_mileage_km: numberOrNull(form.initial_mileage_km),
    next_service_km: numberOrNull(form.next_service_km),
  }
}

function initialForm(vehicle?: Vehicle) {
  return {
    make: vehicle?.make ?? '',
    model: vehicle?.model ?? '',
    year: vehicle?.year != null ? String(vehicle.year) : '',
    body_type: vehicle?.body_type ?? '',
    engine: vehicle?.engine ?? '',
    fuel_type: vehicle?.fuel_type ?? '',
    transmission: vehicle?.transmission ?? '',
    drivetrain: vehicle?.drivetrain ?? '',
    vin: vehicle?.vin ?? '',
    plates: vehicle?.plates ?? '',
    purchase_date: vehicle?.purchase_date ?? '',
    registration_expires: vehicle?.registration_expires ?? '',
    initial_mileage_km:
      vehicle?.initial_mileage_km != null ? String(vehicle.initial_mileage_km) : '',
    next_service_km: vehicle?.next_service_km != null ? String(vehicle.next_service_km) : '',
  }
}

/**
 * Add/edit the vehicle: make/model from the free NHTSA catalog (datalist
 * suggestions, free text always allowed), a 17-character VIN decodes once
 * into the summary fields, and the rest is the user's own data.
 */
export function VehicleModal({
  vehicle,
  onClose,
  onDirtyChange,
  onPendingChange,
  onValidityChange,
}: VehicleModalProps) {
  const createMutation = useCreateVehicleMutation()
  const updateMutation = useUpdateVehicleMutation()
  const makesQuery = useMakesQuery()
  const [form, setForm] = useState(() => initialForm(vehicle))
  const pending = createMutation.isPending || updateMutation.isPending

  const modelsQuery = useModelsQuery(form.make)
  const vinQuery = useVinDecodeQuery(form.vin)
  const incomplete =
    !form.make.trim() || !form.model.trim() || (form.vin.trim().length === 17 && vinQuery.isPending)
  useEffect(() => {
    onValidityChange?.(!incomplete && !pending)
  }, [incomplete, pending, onValidityChange])

  useEffect(() => {
    // Editing an existing vehicle: fields are already known (possibly
    // hand-corrected), so a decode of the stored VIN must not overwrite them.
    if (vehicle) return
    const decoded = vinQuery.data
    if (!decoded) return
    setForm((previous) => {
      if (previous.vin.trim().toUpperCase() !== decoded.vin) return previous
      return {
        ...previous,
        make: decoded.make ?? previous.make,
        model: decoded.model ?? previous.model,
        year: decoded.year != null ? String(decoded.year) : previous.year,
        body_type: decoded.body_type ?? previous.body_type,
        engine: decoded.engine ?? previous.engine,
        fuel_type: decoded.fuel_type ?? previous.fuel_type,
        transmission: decoded.transmission ?? previous.transmission,
        drivetrain: decoded.drivetrain ?? previous.drivetrain,
      }
    })
  }, [vinQuery.data, vehicle])

  const initialSnapshot = JSON.stringify(initialForm(vehicle))
  useEffect(() => {
    onDirtyChange?.(JSON.stringify(form) !== initialSnapshot)
  }, [form, initialSnapshot, onDirtyChange])
  useEffect(() => {
    onPendingChange?.(pending)
  }, [pending, onPendingChange])

  const saveError = vehicle ? updateMutation.error : createMutation.error
  const set = (patch: Partial<typeof form>) => setForm((previous) => ({ ...previous, ...patch }))

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (pending || incomplete) return
    try {
      if (vehicle) {
        await updateMutation.mutateAsync({ id: vehicle.id, body: toBody(form) })
      } else {
        await createMutation.mutateAsync(toBody(form))
      }
      onClose?.()
    } catch {
      // saveError renders the message; typed values stay.
    }
  }

  return (
    <form
      id="vehicle-form"
      onSubmit={(event) => void handleSubmit(event)}
      aria-label={vehicle ? 'Edit vehicle' : 'Add vehicle'}
    >
      <fieldset disabled={pending} className="grid min-w-0 grid-cols-1 gap-4 @md:grid-cols-2">
        <label className="field-label">
          Make
          <Input
            value={form.make}
            onChange={(event) => set({ make: event.target.value })}
            placeholder="Volkswagen"
            autoComplete="off"
            list="car-makes"
          />
          <datalist id="car-makes">
            {(makesQuery.data ?? []).map((make) => (
              <option key={make} value={make} />
            ))}
          </datalist>
        </label>
        <label className="field-label">
          Model
          <Input
            value={form.model}
            onChange={(event) => set({ model: event.target.value })}
            placeholder="Golf"
            autoComplete="off"
            list="car-models"
          />
          <datalist id="car-models">
            {(modelsQuery.data ?? []).map((model) => (
              <option key={model} value={model} />
            ))}
          </datalist>
        </label>
        <label className="field-label">
          Year
          <Input
            type="number"
            min={1900}
            max={2100}
            value={form.year}
            onChange={(event) => set({ year: event.target.value })}
            placeholder="2019"
          />
        </label>
        <label className="field-label">
          Body type
          <Select
            value={form.body_type}
            onChange={(event) => set({ body_type: event.target.value })}
          >
            <option value="">Not set</option>
            {CAR_SILHOUETTE_OPTIONS.map((option) => (
              <option key={option.key} value={option.key}>
                {option.label}
              </option>
            ))}
          </Select>
        </label>
        <label className="field-label">
          Engine
          <Input
            value={form.engine}
            onChange={(event) => set({ engine: event.target.value })}
            placeholder="1.6L 4-cyl"
          />
        </label>
        <label className="field-label">
          Fuel
          <Input
            value={form.fuel_type}
            onChange={(event) => set({ fuel_type: event.target.value })}
            placeholder="Diesel"
          />
        </label>
        <label className="field-label">
          Transmission
          <Input
            value={form.transmission}
            onChange={(event) => set({ transmission: event.target.value })}
            placeholder="Automatic"
          />
        </label>
        <label className="field-label">
          Drivetrain
          <Input
            value={form.drivetrain}
            onChange={(event) => set({ drivetrain: event.target.value })}
            placeholder="FWD"
          />
        </label>
        <label className="field-label @md:col-span-2">
          VIN (chassis number, optional)
          <Input
            value={form.vin}
            onChange={(event) => set({ vin: event.target.value })}
            placeholder="17 characters — decode fills the fields above where a record exists"
            autoComplete="off"
            maxLength={17}
            className="uppercase"
          />
        </label>
        {form.vin.trim().length === 17 && vinQuery.isPending && (
          <p className="text-text-muted text-xs @md:col-span-2">Decoding VIN…</p>
        )}
        {form.vin.trim().length === 17 && vinQuery.isError && (
          <InlineError className="@md:col-span-2">
            VIN decode failed ({vinQuery.error.message}). You can fill the fields by hand.
          </InlineError>
        )}
        {vinQuery.data && (
          <p className="text-text-muted text-xs @md:col-span-2">
            Decoded:{' '}
            {[
              vinQuery.data.engine,
              vinQuery.data.fuel_type,
              vinQuery.data.transmission,
              vinQuery.data.drivetrain,
            ]
              .filter(Boolean)
              .join(' · ') || 'summary filled above'}
          </p>
        )}
        <label className="field-label">
          Plates
          <Input
            value={form.plates}
            onChange={(event) => set({ plates: event.target.value })}
            placeholder="A12-345"
            autoComplete="off"
          />
        </label>
        <label className="field-label">
          Initial mileage (km)
          <Input
            type="number"
            min={0}
            value={form.initial_mileage_km}
            onChange={(event) => set({ initial_mileage_km: event.target.value })}
            placeholder="120000"
          />
        </label>
        <label className="field-label">
          Next small service (km)
          <Input
            type="number"
            min={0}
            value={form.next_service_km}
            onChange={(event) => set({ next_service_km: event.target.value })}
            placeholder="185000"
          />
        </label>
        <label className="field-label">
          Purchase date
          <Input
            type="date"
            value={form.purchase_date}
            onChange={(event) => set({ purchase_date: event.target.value })}
          />
        </label>
        <label className="field-label">
          Registration expires
          <Input
            type="date"
            value={form.registration_expires}
            onChange={(event) => set({ registration_expires: event.target.value })}
          />
        </label>
        {saveError && (
          <InlineError className="@md:col-span-2">
            Could not save the vehicle ({saveError.message}).
          </InlineError>
        )}
      </fieldset>
    </form>
  )
}
