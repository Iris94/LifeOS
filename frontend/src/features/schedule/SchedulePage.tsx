import { useMemo, useState } from 'react'
import { Check, ChevronLeft, ChevronRight, Pencil, Plus, Trash2 } from 'lucide-react'

import { InlineError } from '@/components/feedback/InlineError'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { DomainFinanceSummary } from '@/features/finances/DomainFinanceSummary'
import { DOMAIN_LABELS } from '@/features/finances/display'
import { formatDayMonth, toInputDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import {
  useCompleteNoteMutation,
  useDeleteEventMutation,
  useDeleteNoteMutation,
  useScheduleEventsQuery,
  useScheduleNotesQuery,
} from './api'
import { ScheduleEventModal } from './ScheduleEventModal'
import type { ScheduleEvent } from './schemas'

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'] as const

function daysInMonth(year: number, month: number): number {
  return new Date(year, month + 1, 0).getDate()
}

/** The date an event falls on within the visible month (yearly events roll). */
function occurrenceInMonth(event: ScheduleEvent, year: number, month: number): string | null {
  const [, eventMonth, eventDay] = event.event_date.split('-').map(Number)
  if (event.yearly) {
    if (eventMonth !== month + 1) return null
    const day = Math.min(eventDay, daysInMonth(year, month))
    return `${year}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`
  }
  return event.event_date.startsWith(`${year}-${String(month + 1).padStart(2, '0')}-`)
    ? event.event_date
    : null
}

function monthLabel(year: number, month: number): string {
  return new Date(year, month, 1).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' })
}

export function SchedulePage() {
  const eventsQuery = useScheduleEventsQuery()
  const notesQuery = useScheduleNotesQuery()
  const deleteEvent = useDeleteEventMutation()
  const completeNote = useCompleteNoteMutation()
  const deleteNote = useDeleteNoteMutation()

  const today = useMemo(() => new Date(), [])
  const todayStr = toInputDate(today)
  const [cursor, setCursor] = useState(() => ({
    year: today.getFullYear(),
    month: today.getMonth(),
  }))
  const [selected, setSelected] = useState(todayStr)
  const [eventModal, setEventModal] = useState<{ event?: ScheduleEvent } | null>(null)

  const eventsByDate = useMemo(() => {
    const map = new Map<string, ScheduleEvent[]>()
    for (const event of eventsQuery.data ?? []) {
      const on = occurrenceInMonth(event, cursor.year, cursor.month)
      if (!on) continue
      map.set(on, [...(map.get(on) ?? []), event])
    }
    return map
  }, [eventsQuery.data, cursor])

  const firstWeekday = (new Date(cursor.year, cursor.month, 1).getDay() + 6) % 7
  const cells: { date: string; inMonth: boolean }[] = []
  const totalDays = daysInMonth(cursor.year, cursor.month)
  for (let i = 0; i < 42; i++) {
    const day = i - firstWeekday + 1
    const dateObj = new Date(cursor.year, cursor.month, day)
    cells.push({ date: toInputDate(dateObj), inMonth: day >= 1 && day <= totalDays })
  }

  const shiftMonth = (delta: number) => {
    const next = new Date(cursor.year, cursor.month + delta, 1)
    setCursor({ year: next.getFullYear(), month: next.getMonth() })
  }

  const selectedEvents = eventsByDate.get(selected) ?? []
  const openNotes = (notesQuery.data ?? []).filter((note) => !note.done)

  return (
    <PageContainer grid>
      <PageSection
        title="Calendar"
        className="col-span-12"
        action={
          <span className="flex items-center gap-1">
            <span className="text-text-muted mr-2 text-sm">
              {monthLabel(cursor.year, cursor.month)}
            </span>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label="Previous month"
              onClick={() => shiftMonth(-1)}
            >
              <ChevronLeft />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label="Next month"
              onClick={() => shiftMonth(1)}
            >
              <ChevronRight />
            </Button>
          </span>
        }
      >
        {eventsQuery.isPending ? (
          <Skeleton className="bg-secondary h-96 w-full" />
        ) : eventsQuery.isError ? (
          <InlineError>Could not load the calendar ({eventsQuery.error.message}).</InlineError>
        ) : (
          <>
            <div className="mb-1 grid grid-cols-7 gap-1">
              {WEEKDAYS.map((day) => (
                <p key={day} className="text-text-muted px-1 text-center text-[11px] font-medium">
                  {day}
                </p>
              ))}
            </div>
            <div className="grid grid-cols-7 gap-1">
              {cells.map((cell) => {
                const dayEvents = eventsByDate.get(cell.date) ?? []
                const isToday = cell.date === todayStr
                const isSelected = cell.date === selected
                return (
                  <button
                    key={cell.date}
                    type="button"
                    onClick={() => setSelected(cell.date)}
                    aria-pressed={isSelected}
                    aria-label={`${formatDayMonth(cell.date)}${dayEvents.length ? `, ${dayEvents.length} events` : ''}`}
                    className={cn(
                      'rounded-thumb border-edge flex min-h-20 flex-col gap-1 border p-1.5 text-left transition-colors',
                      isSelected
                        ? 'bg-secondary-hover'
                        : 'bg-surface-card hover:bg-secondary-hover',
                      !cell.inMonth && 'opacity-40',
                      isToday && 'outline-gold outline-2',
                    )}
                  >
                    <span className="text-text-muted text-xs font-semibold">
                      {Number(cell.date.slice(8, 10))}
                    </span>
                    {dayEvents.slice(0, 2).map((event) => (
                      <span
                        key={event.id}
                        className="bg-gold text-on-gold rounded-micro block truncate px-1 text-[10px] leading-4 font-semibold"
                      >
                        {event.title}
                      </span>
                    ))}
                    {dayEvents.length > 2 && (
                      <span className="text-text-muted text-[10px]">
                        +{dayEvents.length - 2} more
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
          </>
        )}
      </PageSection>

      <hr className="rule-fade col-span-12" />

      <PageSection
        title={`Events — ${formatDayMonth(selected)}`}
        className="laptop:col-span-6 col-span-12"
      >
        {selectedEvents.length === 0 ? (
          <p className="text-text-muted text-sm">
            Nothing on this day. Add an event by hand — or mention the date to Neuro.
          </p>
        ) : (
          <ul className="flex flex-col gap-2">
            {selectedEvents.map((event) => (
              <li
                key={event.id}
                className="border-edge bg-surface-card rounded-chat flex items-start gap-2 border px-3 py-2"
              >
                <div
                  className="min-w-0 flex-1 cursor-pointer"
                  onClick={() => setEventModal({ event })}
                >
                  <p className="text-gold-text truncate text-sm font-semibold">{event.title}</p>
                  <p className="text-text-muted mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
                    <span>
                      {event.kind}
                      {event.yearly ? ' · every year' : ''} · remind {event.remind_before_days}d
                      before
                    </span>
                    {event.domain && (
                      <span className="cut-sm bg-secondary text-text px-1.5 py-px font-mono text-[10px] uppercase">
                        {DOMAIN_LABELS[event.domain] ?? event.domain}
                      </span>
                    )}
                    {event.extra_domains.map((extra) => (
                      <span
                        key={extra}
                        className="cut-sm bg-secondary text-text-muted px-1.5 py-px font-mono text-[10px] uppercase"
                      >
                        {DOMAIN_LABELS[extra] ?? extra}
                      </span>
                    ))}
                    {event.amount_bam != null && (
                      <span className="text-gold-text font-semibold tabular-nums">
                        {event.amount_bam.toLocaleString()} KM
                      </span>
                    )}
                  </p>
                  {event.notes && (
                    <p className="text-text-muted mt-1 line-clamp-2 text-sm">{event.notes}</p>
                  )}
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  className="action-edit shrink-0"
                  aria-label={`Edit ${event.title}`}
                  title="Edit"
                  onClick={() => setEventModal({ event })}
                >
                  <Pencil />
                </Button>
                <ConfirmButton
                  variant="ghost"
                  size="icon-sm"
                  className="action-delete shrink-0"
                  aria-label={`Delete ${event.title}`}
                  confirmLabel={event.yearly ? 'Delete this yearly event?' : 'Delete this event?'}
                  disabled={deleteEvent.isPending}
                  onConfirm={() => deleteEvent.mutate(event.id)}
                >
                  <Trash2 />
                </ConfirmButton>
              </li>
            ))}
          </ul>
        )}
        <Button
          type="button"
          variant="primary"
          size="sm"
          className="mt-4"
          onClick={() => setEventModal({})}
        >
          <Plus />
          Add event
        </Button>
      </PageSection>

      <PageSection title="Notes" className="laptop:col-span-6 col-span-12">
        {notesQuery.isPending ? (
          <Skeleton className="bg-secondary h-32 w-full" />
        ) : notesQuery.isError ? (
          <InlineError>Could not load notes ({notesQuery.error.message}).</InlineError>
        ) : openNotes.length === 0 ? (
          <p className="text-text-muted text-sm">
            No notes. Herald adds them from your conversations when something matters.
          </p>
        ) : (
          <ul className="flex flex-col gap-2">
            {openNotes.map((note) => (
              <li
                key={note.id}
                className="border-edge rounded-chat flex items-start gap-2 border px-3 py-2"
              >
                <div className="min-w-0 flex-1">
                  <p className="text-text text-sm whitespace-pre-line">{note.text}</p>
                  {note.on_date && (
                    <p className="text-text-muted text-xs">{formatDayMonth(note.on_date)}</p>
                  )}
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  className="action-done"
                  aria-label="Mark note done"
                  title="Done"
                  disabled={completeNote.isPending}
                  onClick={() => completeNote.mutate(note.id)}
                >
                  <Check />
                </Button>
                <ConfirmButton
                  variant="ghost"
                  size="icon-sm"
                  className="action-delete shrink-0"
                  aria-label="Delete note"
                  confirmLabel="Delete this note?"
                  disabled={deleteNote.isPending}
                  onConfirm={() => deleteNote.mutate(note.id)}
                >
                  <Trash2 />
                </ConfirmButton>
              </li>
            ))}
          </ul>
        )}
      </PageSection>

      <DomainFinanceSummary domain="schedule" />

      {eventModal && (
        <ScheduleEventModal
          event={eventModal.event}
          initialDate={selected}
          onClose={() => setEventModal(null)}
        />
      )}
    </PageContainer>
  )
}
