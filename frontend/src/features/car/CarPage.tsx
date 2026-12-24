import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { CarFront, Pencil, Trash2 } from 'lucide-react'

import { Chart } from '@/components/charts/Chart'
import { createDataTableColumnHelper, DataTable } from '@/components/data/DataTable'
import { InlineError } from '@/components/feedback/InlineError'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { SegmentedPill } from '@/components/ui/segmented-pill'
import { Modal } from '@/components/ui/modal'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { CardButton } from '@/components/widgets/CardButton'
import { NUMERIC_CELL_STYLE } from '@/features/body/workoutAppearance'
import { DomainFinanceSummary } from '@/features/finances/DomainFinanceSummary'
import { openClarification } from '@/features/dashboard/clarification'
import { formatDayMonth, toInputDate } from '@/lib/format'
import { LoadMore, Pager } from '@/components/data/Paging'
import { LAPTOP_QUERY, useMediaQuery } from '@/hooks/useMediaQuery'
import {
  useCreateEntryMutation,
  useDeleteEntryMutation,
  useDeleteVehicleMutation,
  useEntriesInfiniteQuery,
  useEntriesPageQuery,
  useMileagePointsQuery,
  useVehiclesQuery,
} from './api'

const ENTRY_PAGE_SIZE = 10
import type { CarEntry, Vehicle } from './schemas'
import { VehicleModal } from './VehicleModal'

const helper = createDataTableColumnHelper<CarEntry>()

const KIND_LABELS: Record<CarEntry['kind'], string> = {
  mileage: 'Mileage',
  note: 'Note',
  service: 'Service',
}

function VehicleFacts({
  vehicle,
  currentKm,
  lastBigServiceKm,
}: {
  vehicle: Vehicle
  currentKm: number | null
  lastBigServiceKm: number | null
}) {
  const baseKm = currentKm ?? vehicle.initial_mileage_km
  // Big service every 60,000 km anchored at the last big service done
  // (or the purchase mileage as the starting anchor) — not absolute
  // odometer multiples.
  const bigAnchorKm = lastBigServiceKm ?? vehicle.initial_mileage_km
  const nextBigServiceKm = bigAnchorKm != null ? bigAnchorKm + 60_000 : null
  const smallServiceRemaining =
    vehicle.next_service_km != null && baseKm != null ? vehicle.next_service_km - baseKm : null
  const rows: { label: string; value: string }[] = [
    { label: 'Year', value: vehicle.year != null ? String(vehicle.year) : '—' },
    { label: 'Engine', value: vehicle.engine ?? '—' },
    { label: 'Fuel', value: vehicle.fuel_type ?? '—' },
    { label: 'Transmission', value: vehicle.transmission ?? '—' },
    { label: 'Drivetrain', value: vehicle.drivetrain ?? '—' },
    { label: 'VIN', value: vehicle.vin ?? '—' },
    { label: 'Plates', value: vehicle.plates ?? '—' },
    {
      label: 'Purchased',
      value: vehicle.purchase_date ? formatDayMonth(vehicle.purchase_date) : '—',
    },
    {
      label: 'Registration expires',
      value: vehicle.registration_expires ? formatDayMonth(vehicle.registration_expires) : '—',
    },
    {
      label: 'Initial mileage',
      value:
        vehicle.initial_mileage_km != null
          ? `${vehicle.initial_mileage_km.toLocaleString()} km`
          : '—',
    },
    {
      label: 'Current mileage',
      value: currentKm != null ? `${currentKm.toLocaleString()} km` : '—',
    },
    {
      label: 'Next small service',
      value:
        vehicle.next_service_km != null
          ? `${vehicle.next_service_km.toLocaleString()} km${
              smallServiceRemaining != null
                ? smallServiceRemaining > 0
                  ? ` (in ${smallServiceRemaining.toLocaleString()} km)`
                  : ' (due)'
                : ''
            }`
          : '—',
    },
    {
      label: 'Next big service',
      value:
        nextBigServiceKm != null
          ? `${nextBigServiceKm.toLocaleString()} km (every 60,000 km)`
          : '—',
    },
  ]
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5">
      {rows.map((row) => (
        <div key={row.label} className="flex min-w-0 flex-col gap-0.5">
          <dt className="text-text-muted text-xs">{row.label}</dt>
          <dd
            className="text-text min-w-0 truncate text-sm font-medium tabular-nums"
            title={row.value}
          >
            {row.value}
          </dd>
        </div>
      ))}
    </dl>
  )
}

/** Speedometer-style dial (semicircle): the current odometer reading is always in the middle. */
function OdometerDial({ km }: { km: number | null }) {
  const MAX = 300_000
  const cx = 160
  const cy = 150
  const r = 105
  const point = (value: number, radius: number) => {
    const fraction = Math.min(Math.max(value / MAX, 0), 1)
    const radians = ((-90 + fraction * 180) * Math.PI) / 180
    return [cx + radius * Math.sin(radians), cy - radius * Math.cos(radians)] as const
  }
  const [startX, startY] = point(0, r)
  const fraction = km != null ? Math.min(Math.max(km / MAX, 0), 1) : 0
  const [arcX, arcY] = point(km ?? 0, r)
  const [needleX, needleY] = point(km ?? 0, r - 14)
  const [endX, endY] = point(MAX, r)
  const arc = (from: readonly [number, number], to: readonly [number, number]) =>
    `M ${from[0]} ${from[1]} A ${r} ${r} 0 0 1 ${to[0]} ${to[1]}`
  return (
    <svg viewBox="0 0 320 205" aria-hidden="true" className="mx-auto h-auto w-full max-w-xs">
      <path
        d={arc([startX, startY], [endX, endY])}
        fill="none"
        stroke="var(--edge)"
        strokeWidth="10"
        strokeLinecap="round"
      />
      {fraction > 0 && (
        <path
          d={arc([startX, startY], [arcX, arcY])}
          fill="none"
          stroke="var(--gold)"
          strokeWidth="10"
          strokeLinecap="round"
        />
      )}
      {[0, 50_000, 100_000, 150_000, 200_000, 250_000, 300_000].map((value) => {
        const [x, y] = point(value, r - 24)
        return (
          <text
            key={value}
            x={x}
            y={y}
            textAnchor="middle"
            dominantBaseline="middle"
            fontSize="10"
            fill="var(--text-muted)"
          >
            {value === 0 ? '0' : `${value / 1000}k`}
          </text>
        )
      })}
      <line
        x1={cx}
        y1={cy}
        x2={needleX}
        y2={needleY}
        stroke="var(--gold)"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <circle cx={cx} cy={cy} r="7" fill="var(--gold)" />
      <text
        x={cx}
        y={cy - 30}
        textAnchor="middle"
        fontSize="9"
        letterSpacing="2"
        fill="var(--text-muted)"
      >
        CURRENT
      </text>
      <text
        x={cx}
        y={cy + 34}
        textAnchor="middle"
        fontSize="21"
        fontWeight="600"
        fill="var(--text)"
      >
        {km != null ? `${km.toLocaleString()} km` : '— km'}
      </text>
    </svg>
  )
}

export function CarPage() {
  const vehiclesQuery = useVehiclesQuery()
  const vehicles = vehiclesQuery.data ?? []
  const [selectedVehicleId, setSelectedVehicleId] = useState<string | null>(null)
  const vehicle = vehicles.find((v) => v.id === selectedVehicleId) ?? vehicles[0] ?? null
  const isDesktop = useMediaQuery(LAPTOP_QUERY)
  const [entryPage, setEntryPage] = useState(0)
  useEffect(() => {
    setEntryPage(0)
  }, [vehicle?.id])
  const pagedEntries = useEntriesPageQuery(
    vehicle?.id,
    ENTRY_PAGE_SIZE,
    entryPage * ENTRY_PAGE_SIZE,
    isDesktop,
  )
  const endlessEntries = useEntriesInfiniteQuery(vehicle?.id, ENTRY_PAGE_SIZE, !isDesktop)
  const pointsQuery = useMileagePointsQuery(vehicle?.id)
  const entriesQuery = isDesktop ? pagedEntries : endlessEntries
  const createEntry = useCreateEntryMutation()
  const deleteEntry = useDeleteEntryMutation()
  const deleteVehicle = useDeleteVehicleMutation()

  const [modalOpen, setModalOpen] = useState(false)
  const [formVehicle, setFormVehicle] = useState<Vehicle | undefined>(undefined)
  const [modalDirty, setModalDirty] = useState(false)
  const [modalPending, setModalPending] = useState(false)
  const [modalValid, setModalValid] = useState(false)
  const [mileageKm, setMileageKm] = useState('')
  const [serviceModalOpen, setServiceModalOpen] = useState(false)
  const [serviceDate, setServiceDate] = useState(() => toInputDate(new Date()))
  const [serviceKm, setServiceKm] = useState('')
  const [serviceType, setServiceType] = useState<'small' | 'big'>('small')
  const [serviceNote, setServiceNote] = useState('')
  const [opinion, setOpinion] = useState('')

  const entries = isDesktop
    ? (pagedEntries.data?.items ?? [])
    : (endlessEntries.data?.pages.flatMap((page) => page.items) ?? [])
  const entriesTotal = pagedEntries.data?.total ?? endlessEntries.data?.pages.at(-1)?.total ?? 0
  const entryPageCount = Math.max(1, Math.ceil(entriesTotal / ENTRY_PAGE_SIZE))
  const mileagePoints = pointsQuery.data?.points ?? []
  const currentKm = pointsQuery.data?.current_km ?? vehicle?.initial_mileage_km ?? null
  const lastBigServiceKm = pointsQuery.data?.last_big_service_km ?? null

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
        cell: (info) => (
          <span className="whitespace-pre-line">{info.row.original.text || '—'}</span>
        ),
        meta: { mobile: 'title' },
      }),
      helper.display({
        id: 'actions',
        header: () => <span className="sr-only">Actions</span>,
        cell: (info) => (
          <ConfirmButton
            variant="ghost"
            size="icon-sm"
            className="action-delete"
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

  const openEdit = () => {
    setModalDirty(false)
    setModalPending(false)
    setModalValid(false)
    setFormVehicle(vehicle ?? undefined)
    setModalOpen(true)
  }
  const openManualAdd = () => {
    setModalDirty(false)
    setModalPending(false)
    setModalValid(false)
    setFormVehicle(undefined)
    setModalOpen(true)
  }

  // The odometer input always starts from the current reading and the
  // date is simply today. A manual reading may go below the current one
  // to correct an imprecise phone/chat reading: dated today, it becomes
  // the latest reading and therefore the current km.
  useEffect(() => {
    if (currentKm != null) setMileageKm(String(currentKm))
  }, [currentKm])

  const submitMileage = async (event: FormEvent) => {
    event.preventDefault()
    if (!vehicle) return
    const km = Number.parseInt(mileageKm, 10)
    if (!Number.isFinite(km) || km < 0) return
    try {
      await createEntry.mutateAsync({
        vehicleId: vehicle.id,
        kind: 'mileage',
        mileage_km: km,
        text: '',
        occurred_on: toInputDate(new Date()),
      })
    } catch {
      // The mutation error renders below the form.
    }
  }

  const submitService = async (event: FormEvent) => {
    event.preventDefault()
    if (!vehicle || !serviceDate) return
    const parsedKm = serviceKm.trim() === '' ? null : Number.parseInt(serviceKm, 10)
    if (serviceKm.trim() !== '' && !Number.isFinite(parsedKm)) return
    try {
      const label = serviceType === 'small' ? 'Small service' : 'Big service'
      await createEntry.mutateAsync({
        vehicleId: vehicle.id,
        kind: 'service',
        mileage_km: parsedKm,
        text: serviceNote.trim() ? `${label} — ${serviceNote.trim()}` : label,
        occurred_on: serviceDate,
      })
      setServiceKm('')
      setServiceNote('')
      setServiceDate(toInputDate(new Date()))
      setServiceModalOpen(false)
    } catch {
      // The mutation error renders in the modal.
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
          onClick={openManualAdd}
        >
          <CarFront aria-hidden="true" className="text-gold size-8" />
          <span className="text-text text-sm font-semibold">Add vehicle</span>
          <span className="text-text-muted text-xs">Make, model and the basics — VIN optional</span>
        </CardButton>
      </div>

      {vehicles.length > 1 && (
        <div className="col-span-12">
          <SegmentedPill<string>
            options={vehicles.map((v) => ({
              value: v.id,
              label: `${v.make} ${v.model}`,
            }))}
            value={vehicle?.id ?? ''}
            onChange={setSelectedVehicleId}
            ariaLabel="Vehicle"
          />
        </div>
      )}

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
            className="laptop:col-span-6 col-span-12"
            action={
              <span className="flex items-center gap-1">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  className="action-edit"
                  aria-label="Edit vehicle"
                  title="Edit vehicle"
                  onClick={openEdit}
                >
                  <Pencil />
                </Button>
                <ConfirmButton
                  variant="ghost"
                  size="icon-sm"
                  className="action-delete"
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
            <VehicleFacts
              vehicle={vehicle}
              currentKm={currentKm}
              lastBigServiceKm={lastBigServiceKm}
            />
          </PageSection>

          <PageSection title="Mileage" className="laptop:col-span-6 col-span-12">
            {pointsQuery.isPending ? (
              <Skeleton className="bg-secondary h-80 w-full" />
            ) : mileagePoints.length === 0 ? (
              <p className="text-text-muted text-sm">
                No odometer readings yet. Add the first one in the Odometer panel below.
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
          </PageSection>

          <PageSection title="Odometer" className="laptop:col-span-6 col-span-12">
            <OdometerDial km={currentKm} />
            <form
              onSubmit={(event) => void submitMileage(event)}
              className="mt-4 flex items-end gap-3"
              aria-label="Add odometer reading"
            >
              <label className="field-label min-w-0 flex-1">
                Kilometres
                <Input
                  type="number"
                  min={0}
                  value={mileageKm}
                  onChange={(e) => setMileageKm(e.target.value)}
                  placeholder="195400"
                />
              </label>
              <Button
                type="submit"
                variant="primary"
                disabled={
                  createEntry.isPending ||
                  mileageKm.trim() === '' ||
                  Number.parseInt(mileageKm, 10) < 0
                }
              >
                Add km
              </Button>
              <Button type="button" variant="secondary" onClick={() => setServiceModalOpen(true)}>
                Log service
              </Button>
            </form>
            {createEntry.isError && (
              <InlineError className="mt-3">
                Could not save it ({createEntry.error.message}).
              </InlineError>
            )}
          </PageSection>

          <PageSection title="Your take" className="laptop:col-span-6 col-span-12">
            <form
              onSubmit={(event) => void submitOpinion(event)}
              aria-label="Add a note about the car"
            >
              <label className="field-label">
                Opinion
                <Textarea
                  value={opinion}
                  onChange={(e) => setOpinion(e.target.value)}
                  placeholder="What did you notice about the car?"
                  rows={7}
                  className="min-h-32"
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

          <DomainFinanceSummary domain="car" />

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
            {isDesktop ? (
              <Pager
                page={entryPage}
                pageCount={entryPageCount}
                total={entriesTotal}
                noun={['entry', 'entries']}
                disabled={pagedEntries.isFetching}
                onPage={setEntryPage}
              />
            ) : (
              endlessEntries.hasNextPage && (
                <LoadMore
                  fetching={endlessEntries.isFetchingNextPage}
                  onLoad={() => void endlessEntries.fetchNextPage()}
                />
              )
            )}
          </PageSection>
        </>
      )}

      <Modal
        open={modalOpen}
        onOpenChange={(open) => {
          if (!open) setModalOpen(false)
        }}
        title={formVehicle ? 'Edit vehicle' : 'Add vehicle'}
        dirty={modalDirty}
        busyLabel={modalPending ? 'Saving vehicle' : undefined}
        footer={
          modalOpen && (
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setModalOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" form="vehicle-form" variant="primary" disabled={!modalValid}>
                {formVehicle ? 'Save' : 'Add vehicle'}
              </Button>
            </div>
          )
        }
      >
        {modalOpen && (
          <VehicleModal
            key={formVehicle?.id ?? 'new'}
            vehicle={formVehicle}
            onClose={() => setModalOpen(false)}
            onDirtyChange={setModalDirty}
            onPendingChange={setModalPending}
            onValidityChange={setModalValid}
          />
        )}
      </Modal>

      <Modal
        open={serviceModalOpen}
        onOpenChange={(open) => {
          if (!open) setServiceModalOpen(false)
        }}
        title="Log service"
        dirty={serviceKm !== '' || serviceNote !== ''}
        busyLabel={createEntry.isPending ? 'Saving service' : undefined}
        footer={
          serviceModalOpen && (
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setServiceModalOpen(false)}>
                Cancel
              </Button>
              <Button
                type="submit"
                form="car-service-form"
                variant="primary"
                disabled={createEntry.isPending || !serviceDate}
              >
                Log service
              </Button>
            </div>
          )
        }
      >
        <form
          id="car-service-form"
          aria-label="Log a service"
          onSubmit={(event) => void submitService(event)}
          className="flex flex-col gap-4"
        >
          <fieldset disabled={createEntry.isPending} className="grid grid-cols-2 gap-4">
            <label className="field-label">
              Date
              <Input
                type="date"
                value={serviceDate}
                onChange={(e) => setServiceDate(e.target.value)}
              />
            </label>
            <label className="field-label">
              Kilometres (optional)
              <Input
                type="number"
                min={0}
                value={serviceKm}
                onChange={(e) => setServiceKm(e.target.value)}
                placeholder={currentKm != null ? String(currentKm) : '195400'}
              />
            </label>
            <label className="field-label col-span-2">
              Type
              <Select
                value={serviceType}
                onChange={(e) => setServiceType(e.target.value as 'small' | 'big')}
              >
                <option value="small">Small service</option>
                <option value="big">Big service</option>
              </Select>
            </label>
            <label className="field-label col-span-2">
              Note (optional)
              <Textarea
                value={serviceNote}
                onChange={(e) => setServiceNote(e.target.value)}
                placeholder="Oil and filters…"
                className="min-h-32"
              />
            </label>
          </fieldset>
          {createEntry.isError && (
            <InlineError>Could not save it ({createEntry.error.message}).</InlineError>
          )}
        </form>
      </Modal>
    </PageContainer>
  )
}
