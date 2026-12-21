import { useState, type FormEvent } from 'react'

import { InlineError } from '@/components/feedback/InlineError'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Modal } from '@/components/ui/modal'
import { Select } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { openClarification } from '@/features/dashboard/clarification'
import { DOMAIN_LABELS } from '@/features/finances/display'
import { useCreateEventMutation, useDeleteEventMutation, useUpdateEventMutation } from './api'
import type { ScheduleEvent, ScheduleEventKind } from './schemas'

const KIND_OPTIONS: { value: ScheduleEventKind; label: string }[] = [
  { value: 'event', label: 'Event' },
  { value: 'birthday', label: 'Birthday' },
  { value: 'deadline', label: 'Deadline' },
  { value: 'appointment', label: 'Appointment' },
  { value: 'reminder', label: 'Reminder' },
]

function initialForm(event: ScheduleEvent | undefined, initialDate: string) {
  return {
    title: event?.title ?? '',
    event_date: event?.event_date ?? initialDate,
    kind: (event?.kind ?? 'event') as ScheduleEventKind,
    yearly: event?.yearly ?? false,
    remind_before_days: event ? String(event.remind_before_days) : '7',
    notes: event?.notes ?? '',
    domain: event?.domain ?? '',
    extra_domains: event?.extra_domains ?? [],
    amount_bam: event?.amount_bam != null ? String(event.amount_bam) : '',
  }
}

/** Add or edit one calendar event by hand (outside chat). */
export function ScheduleEventModal({
  event,
  initialDate,
  onClose,
}: {
  event?: ScheduleEvent
  initialDate: string
  onClose: () => void
}) {
  const create = useCreateEventMutation()
  const update = useUpdateEventMutation()
  const deleteEvent = useDeleteEventMutation()
  const [form, setForm] = useState(() => initialForm(event, initialDate))
  const set = (patch: Partial<typeof form>) => setForm((current) => ({ ...current, ...patch }))

  const initial = initialForm(event, initialDate)
  const dirty = JSON.stringify(form) !== JSON.stringify(initial)
  const pending = create.isPending || update.isPending || deleteEvent.isPending
  const error = create.error ?? update.error ?? deleteEvent.error
  const remind = Number.parseInt(form.remind_before_days, 10)
  const amountRaw = form.amount_bam.trim()
  const amount = amountRaw === '' ? null : Number.parseFloat(amountRaw)
  const incomplete =
    !form.title.trim() ||
    !form.event_date ||
    !Number.isFinite(remind) ||
    (amountRaw !== '' && (!Number.isFinite(amount) || (amount ?? 0) <= 0))

  const handleSubmit = async (submitEvent: FormEvent) => {
    submitEvent.preventDefault()
    if (incomplete || pending) return
    const body = {
      title: form.title.trim(),
      event_date: form.event_date,
      kind: form.kind,
      yearly: form.yearly,
      remind_before_days: remind,
      notes: form.notes.trim(),
      domain: form.domain || null,
      extra_domains: form.extra_domains.filter((value) => value !== form.domain),
      amount_bam: amount,
    }
    try {
      if (event) {
        await update.mutateAsync({ id: event.id, body })
      } else {
        const created = await create.mutateAsync(body)
        if (created.clarification) openClarification(created.clarification)
      }
      onClose()
    } catch {
      // The mutation error renders in the form; values stay.
    }
  }

  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      title={event ? 'Edit event' : 'Add event'}
      dirty={dirty}
      busyLabel={pending ? 'Saving event' : undefined}
      footer={
        <div className="flex items-center justify-between gap-2">
          <span>
            {event && (
              <ConfirmButton
                variant="ghost"
                size="sm"
                className="action-delete"
                confirmLabel="Delete this event?"
                disabled={deleteEvent.isPending}
                onConfirm={() => {
                  void deleteEvent.mutateAsync(event.id).then(onClose, () => {})
                }}
              >
                Delete
              </ConfirmButton>
            )}
          </span>
          <span className="flex gap-2">
            <Button type="button" variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button
              type="submit"
              form="schedule-event-form"
              variant="primary"
              disabled={incomplete || pending}
            >
              {event ? 'Save' : 'Add event'}
            </Button>
          </span>
        </div>
      }
    >
      <form
        id="schedule-event-form"
        aria-label={event ? 'Edit event' : 'Add event'}
        onSubmit={(submitEvent) => void handleSubmit(submitEvent)}
        className="flex flex-col gap-4"
      >
        <fieldset disabled={pending} className="laptop:grid-cols-2 grid grid-cols-1 gap-4">
          <label className="field-label laptop:col-span-2">
            Title
            <Input
              value={form.title}
              onChange={(e) => set({ title: e.target.value })}
              placeholder="Nova godina"
              autoComplete="off"
            />
          </label>
          <label className="field-label">
            Date
            <Input
              type="date"
              value={form.event_date}
              onChange={(e) => set({ event_date: e.target.value })}
            />
          </label>
          <label className="field-label">
            Type
            <Select
              value={form.kind}
              onChange={(e) => set({ kind: e.target.value as ScheduleEventKind })}
            >
              {KIND_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </label>
          <label className="field-label">
            Repeats every year
            <Select
              value={form.yearly ? 'yearly' : 'once'}
              onChange={(e) => set({ yearly: e.target.value === 'yearly' })}
            >
              <option value="once">Once</option>
              <option value="yearly">Every year</option>
            </Select>
          </label>
          <label className="field-label">
            Remind me before (days)
            <Input
              type="number"
              min={0}
              max={365}
              value={form.remind_before_days}
              onChange={(e) => set({ remind_before_days: e.target.value })}
            />
          </label>
          <label className="field-label">
            Domain tag (optional)
            <Select value={form.domain} onChange={(e) => set({ domain: e.target.value })}>
              <option value="">No domain</option>
              {Object.entries(DOMAIN_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </label>
          <fieldset className="field-label">
            <span>Also visible in (optional)</span>
            <span className="flex flex-wrap gap-2">
              {Object.entries(DOMAIN_LABELS)
                .filter(([value]) => value !== form.domain)
                .map(([value, label]) => (
                  <label key={value} className="flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={form.extra_domains.includes(value)}
                      onChange={(toEvent) =>
                        set({
                          extra_domains: toEvent.target.checked
                            ? [...form.extra_domains, value]
                            : form.extra_domains.filter((item) => item !== value),
                        })
                      }
                    />
                    {label}
                  </label>
                ))}
            </span>
          </fieldset>
          <label className="field-label">
            Amount (KM, optional)
            <Input
              type="number"
              min={0}
              step="0.01"
              value={form.amount_bam}
              onChange={(e) => set({ amount_bam: e.target.value })}
              placeholder="—"
            />
          </label>
          <label className="field-label laptop:col-span-2">
            Notes (optional)
            <Textarea
              value={form.notes}
              onChange={(e) => set({ notes: e.target.value })}
              placeholder="Anything worth remembering about this date…"
              className="min-h-32"
              maxLength={2000}
            />
          </label>
        </fieldset>
        {error && <InlineError>Could not save the event ({error.message}).</InlineError>}
      </form>
    </Modal>
  )
}
