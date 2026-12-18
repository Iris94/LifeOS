import { useMemo, useState, type FormEvent } from 'react'
import { CarFront, Pencil, Trash2 } from 'lucide-react'

import { Chart } from '@/components/charts/Chart'
import { createDataTableColumnHelper, DataTable } from '@/components/data/DataTable'
import { InlineError } from '@/components/feedback/InlineError'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Modal } from '@/components/ui/modal'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { CardButton } from '@/components/widgets/CardButton'
import { NUMERIC_CELL_STYLE } from '@/features/body/workoutAppearance'
import { DomainFinanceForm } from '@/features/finances/DomainFinanceForm'
import { openClarification } from '@/features/dashboard/clarification'
import { formatDayMonth, toInputDate } from '@/lib/format'
import {
  useCreateEntryMutation,
  useDeleteEntryMutation,
  useDeleteVehicleMutation,
  useEntriesQuery,
  useVehiclesQuery,
} from './api'
import { CarSilhouette } from './CarSilhouette'
import type { CarEntry, Vehicle } from './schemas'
import { VehicleModal } from './VehicleModal'

const helper = createDataTableColumnHelper<CarEntry>()

const KIND_LABELS: Record<CarEntry['kind'], string> = {
  mileage: 'Mileage',
  note: 'Note',
}

function VehicleFacts({ vehicle, currentKm }: { vehicle: Vehicle; currentKm: number | null }) {
  const rows: { label: string; value: string }[] = [
    { label: 'Year', value: vehicle.year != null ? String(vehicle.year) : '—' },
    { label: 'Engine', value: vehicle.engine ?? '—' },
    { label: 'Fuel', value: vehicle.fuel_type ?? '—' },
    { label: 'Transmission', value: vehicle.transmission ?? '—' },
    { label: 'Drivetrain', value: vehicle.drivetrain ?? '—' },
    { label: 'VIN', value: vehicle.vin ?? '—' },
    { label: 'Plates', value: vehicle.plates ?? '—' },
    { label: 'Purchased', value: vehicle.purchase_date ? formatDayMonth(vehicle.purchase_date) : '—' },
    {
      label: 'Registration expires',
      value: vehicle.registration_expires ? formatDayMonth(vehicle.registration_expires) : '—',
    },
    {
      label: 'Initial mileage',
      value: vehicle.initial_mileage_km != null ? `${vehicle.initial_mileage_km.toLocaleString()} km` : '—',
    },
    { label: 'Current mileage', value: currentKm != null ? `${currentKm.toLocaleString()} km` : '—' },
  ]
  return (
    <dl className="flex flex-col gap-2">
      {rows.map((row) => (
        <div key={row.label} className="flex items-baseline justify-between gap-3">
          <dt className="text-text-muted text-xs">{row.label}</dt>
          <dd className="text-text min-w-0 truncate text-sm font-medium">{row.value}</dd>
        </div>
      ))}
    </dl>
  )
}

export function CarPage() {
  const vehiclesQuery = useVehiclesQuery()
  const vehicle = vehiclesQuery.data?.[0] ?? null
  const entriesQuery = useEntriesQuery(vehicle?.id)
  const createEntry = useCreateEntryMutation()
  const deleteEntry = useDeleteEntryMutation()
  const deleteVehicle = useDeleteVehicleMutation()

  const [modalOpen, setModalOpen] = useState(false)
  const [modalDirty, setModalDirty] = useState(false)
  const [modalPending, setModalPending] = useState(false)
  const [mileageDate, setMileageDate] = useState(() => toInputDate(new Date()))
  const [mileageKm, setMileageKm] = useState('')
  const [mileageNote, setMileageNote] = useState('')
  const [opinion, setOpinion] = useState('')

  const entries = entriesQuery.data ?? []
  const mileagePoints = useMemo(
    () =>
      entries
        .filter((entry) => entry.kind === 'mileage' && entry.mileage_km !== null)
        .map((entry) => ({ date: entry.occurred_on, km: entry.mileage_km as number })),
    [entries],
  )
  const currentKm =
    mileagePoints.length > 0 ? mileagePoints[mileagePoints.length - 1].km : (vehicle?.initial_mileage_km ?? null)

  const columns = useMemo(
    () => [
      helper.accessor('occurred_on', {
        header: 'Date',
        sortFn: 'text',
        cell: (info) => (
          <span className="whitespace-nowrap">{formatDayMonth(info.row.original.occurred_on)}</span>
        ),
        meta: { mobile: 'subtitle' },
      }),
      helper.accessor('kind', {
        header: 'Type',
        sortFn: 'alphanumeric',
        cell: (info) => KIND_LABELS[info.row.original.kind],
        meta: { mobile: 'meta' },
      }),
      helper.accessor((row) => row.mileage_km ?? '', {
        id: 'mileage_km',
        header: 'Mileage',
        sortFn: 'basic',
        cell: (info) =>
          info.row.original.mileage_km != null ? (
            <span className="text-gold-text font-semibold whitespace-nowrap tabular-nums">
              {info.row.original.mileage_km.toLocaleString()} km
            </span>
          ) : (
            <span className="text-text-muted">—</span>
          ),
        meta: { mobile: 'value', align: 'right', style: () => NUMERIC_CELL_STYLE },
      }),
      helper.accessor('text', {
        header: 'Note',
        sortFn: 'text',
        cell: (info) => <span className="whitespace-pre-line">{info.row.original.text || '—'}</span>,
        meta: { mobile: 'title' },
      }),
      helper.display({
        id: 'actions',
        header: () => <span className="sr-only">Actions</span>,
        cell: (info) => (
          <ConfirmButton
            variant="ghost"
            size="icon-sm"
            aria-label={`Delete entry from ${info.row.original.occurred_on}`}
            confirmLabel="Delete this entry?"
            disabled={deleteEntry.isPending}
            onConfirm={() =>
              vehicle && deleteEntry.mutate({ vehicleId: vehicle.id, id: info.row.original.id })
            }
          >
            <Trash2 />
          </ConfirmButton>
        ),
        meta: { mobile: 'actions' },
      }),
    ],
    [deleteEntry.isPending, vehicle],
  )

  const openAdd = () => {
    setModalDirty(false)
    setModalPending(false)
    setModalOpen(true)
  }

  const submitMileage = async (event: FormEvent) => {
    event.preventDefault()
    if (!vehicle) return
    const km = Number.parseInt(mileageKm, 10)
    if (!Number.isFinite(km) || !mileageDate) return
    try {
      await createEntry.mutateAsync({
        vehicleId: vehicle.id,
        kind: 'mileage',
        mileage_km: km,
        text: mileageNote.trim(),
        occurred_on: mileageDate,
      })
      setMileageKm('')
      setMileageNote('')
    } catch {
      // The mutation error renders below the form.
    }
  }

  const submitOpinion = async (event: FormEvent) => {
    event.preventDefault()
    if (!vehicle || !opinion.trim()) return
    try {
      const entry = await createEntry.mutateAsync({
        vehicleId: vehicle.id,
        kind: 'note',
        text: opinion.trim(),
        occurred_on: toInputDate(new Date()),
      })
      setOpinion('')
      if (entry.clarification) openClarification(entry.clarification)
    } catch {
      // The mutation error renders below the form.
    }
  }

  return (
    <PageContainer grid>
      <div className="button-card-grid col-span-12">
        <CardButton
          className="items-center justify-center gap-2 text-center"
          onClick={openAdd}
        >
          <CarFront aria-hidden="true" className="text-gold size-8" />
          <span className="text-text text-sm font-semibold">
            {vehicle ? 'Edit vehicle' : 'Add vehicle'}
          </span>
          <span className="text-text-muted text-xs">
            {vehicle ? `${vehicle.make} ${vehicle.model}` : 'Pick a make and model, or decode a VIN'}
          </span>
        </CardButton>
      </div>

      {vehiclesQuery.isPending ? (
        <Skeleton className="bg-secondary col-span-12 h-80 w-full" />
      ) : vehiclesQuery.isError ? (
        <InlineError className="col-span-12">
          Could not load the vehicle ({vehiclesQuery.error.message}).
        </InlineError>
      ) : !vehicle ? (
        <PageSection title="Vehicle" className="col-span-12">
          <p className="text-text-muted text-sm">
            No vehicle yet. Add yours above — the weekly review will then watch the odometer,
            registration date and your notes.
          </p>
        </PageSection>
      ) : (
        <>
          <hr className="rule-fade col-span-12" />

          <PageSection
            title={`${vehicle.make} ${vehicle.model}`}
            className="col-span-12 laptop:col-span-4"
            action={
              <span className="flex items-center gap-1">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label="Edit vehicle"
                  title="Edit vehicle"
                  onClick={openAdd}
                >
                  <Pencil />
                </Button>
                <ConfirmButton
                  variant="ghost"
                  size="icon-sm"
                  className="text-gold-text"
                  aria-label="Delete vehicle"
                  confirmLabel="Delete this vehicle and its entries?"
                  disabled={deleteVehicle.isPending}
                  onConfirm={() => deleteVehicle.mutate(vehicle.id)}
                >
                  <Trash2 />
                </ConfirmButton>
              </span>
            }
          >
            <CarSilhouette bodyType={vehicle.body_type} className="mb-4" />
            <VehicleFacts vehicle={vehicle} currentKm={currentKm} />
          </PageSection>

          <PageSection title="Mileage" className="col-span-12 laptop:col-span-6">
            {entriesQuery.isPending ? (
              <Skeleton className="bg-secondary h-80 w-full" />
            ) : mileagePoints.length === 0 ? (
              <p className="text-text-muted text-sm">
                No odometer readings yet. Add the first one below.
              </p>
            ) : (
              <Chart
                type="area"
                label="Odometer by date"
                data={mileagePoints}
                xKey="date"
                series={[{ key: 'km', label: 'Kilometres', color: 'var(--gold)' }]}
                formatX={(value) => formatDayMonth(value.slice(0, 10))}
                formatValue={(value) => `${value.toLocaleString()} km`}
              />
            )}
            <form
              onSubmit={(event) => void submitMileage(event)}
              className="mt-4 grid grid-cols-2 gap-3 laptop:grid-cols-[10rem_9rem_1fr_auto]"
              aria-label="Add odometer reading"
            >
              <label className="field-label">
                Date
                <Input type="date" value={mileageDate} onChange={(e) => setMileageDate(e.target.value)} />
              </label>
              <label className="field-label">
                Kilometres
                <Input
                  type="number"
                  min={0}
                  value={mileageKm}
                  onChange={(e) => setMileageKm(e.target.value)}
                  placeholder="121400"
                />
              </label>
              <label className="field-label">
                Note (optional)
                <Input
                  value={mileageNote}
                  onChange={(e) => setMileageNote(e.target.value)}
                  placeholder="After the trip to…"
                />
              </label>
              <div className="flex items-end">
                <Button type="submit" variant="primary" disabled={createEntry.isPending}>
                  Add
                </Button>
              </div>
            </form>
            {createEntry.isError && (
              <InlineError className="mt-3">
                Could not save it ({createEntry.error.message}).
              </InlineError>
            )}
          </PageSection>

          <PageSection title="Your take" className="col-span-12 laptop:col-span-2">
            <form onSubmit={(event) => void submitOpinion(event)} aria-label="Add a note about the car">
              <label className="field-label">
                Opinion
                <Textarea
                  value={opinion}
                  onChange={(e) => setOpinion(e.target.value)}
                  placeholder="What did you notice about the car?"
                  rows={4}
                />
              </label>
              <Button
                type="submit"
                variant="secondary"
                className="mt-3 w-full"
                disabled={createEntry.isPending || !opinion.trim()}
              >
                Save note
              </Button>
            </form>
          </PageSection>

          <hr className="rule-fade col-span-12" />

          <PageSection title="Entries" className="col-span-12">
            <DataTable
              columns={columns}
              data={entries}
              loading={entriesQuery.isPending}
              error={
                entriesQuery.isError
                  ? `Could not load entries (${entriesQuery.error.message}).`
                  : null
              }
              emptyText="No entries yet."
            />
          </PageSection>

          <DomainFinanceForm domain="car" />
        </>
      )}

      <Modal
        open={modalOpen}
        onOpenChange={(open) => {
          if (!open) setModalOpen(false)
        }}
        title={vehicle ? 'Edit vehicle' : 'Add vehicle'}
        dirty={modalDirty}
        busyLabel={modalPending ? 'Saving vehicle' : undefined}
      >
        {modalOpen && (
          <VehicleModal
            key={vehicle?.id ?? 'new'}
            vehicle={vehicle ?? undefined}
            onClose={() => setModalOpen(false)}
            onDirtyChange={setModalDirty}
            onPendingChange={setModalPending}
          />
        )}
      </Modal>
    </PageContainer>
  )
}
