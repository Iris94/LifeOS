import { useState, type FormEvent } from 'react'

import { InlineError } from '@/components/feedback/InlineError'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Modal } from '@/components/ui/modal'
import { SegmentedPill } from '@/components/ui/segmented-pill'
import { Select } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { useGoalsQuery } from '@/features/goals/api'
import { useCreateHuntMutation, useUpdateHuntMutation } from './api'
import { KIND_LABELS, STATUS_LABELS, WEEKDAY_LABELS } from './display'
import type { Hunt, HuntBody, HuntKind, HuntStatus } from './schemas'

type Preset = 'once' | 'daily' | 'interval' | 'weekly' | 'monthly_day'

const PRESETS: { value: Preset; label: string }[] = [
  { value: 'once', label: 'Once' },
  { value: 'daily', label: 'Daily' },
  { value: 'interval', label: 'N days' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'monthly_day', label: 'Monthly' },
]

function presetOf(hunt?: Hunt): {
  preset: Preset
  interval: string
  weekday: string
  monthDay: string
} {
  if (!hunt) return { preset: 'weekly', interval: '7', weekday: '0', monthDay: '15' }
  return {
    preset: hunt.schedule_kind as Preset,
    interval: String(hunt.interval_days),
    weekday: String(hunt.weekday ?? 0),
    monthDay: String(hunt.month_day),
  }
}

function initialForm(hunt?: Hunt) {
  return {
    title: hunt?.title ?? '',
    description: hunt?.description ?? '',
    kind: (hunt?.kind ?? 'custom') as HuntKind,
    status: (hunt?.status ?? 'active') as HuntStatus,
    keywords: (hunt?.keywords ?? []).join(', '),
    include_domains: (hunt?.include_domains ?? []).join(', '),
    exclude_terms: (hunt?.exclude_terms ?? []).join(', '),
    geography: hunt?.geography ?? '',
    price_min: hunt?.price_min != null ? String(hunt.price_min) : '',
    price_max: hunt?.price_max != null ? String(hunt.price_max) : '',
    price_currency: hunt?.price_currency ?? '',
    max_age_days: String(hunt?.max_age_days ?? 30),
    want_contacts: hunt?.want_contacts ?? true,
    goal_id: hunt?.goal_id ?? '',
    ...presetOf(hunt),
  }
}
type Form = ReturnType<typeof initialForm>

function list(value: string): string[] {
  return value
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
}

function scheduleOf(
  form: Form,
): Pick<HuntBody, 'schedule_kind' | 'interval_days' | 'weekday' | 'month_day'> {
  switch (form.preset) {
    case 'once':
      return { schedule_kind: 'once', interval_days: 1, weekday: null, month_day: 15 }
    case 'daily':
      return { schedule_kind: 'daily', interval_days: 1, weekday: null, month_day: 15 }
    case 'interval':
      return {
        schedule_kind: 'interval',
        interval_days: Math.min(30, Math.max(1, Number(form.interval) || 2)),
        weekday: null,
        month_day: 15,
      }
    case 'weekly':
      return {
        schedule_kind: 'weekly',
        interval_days: 7,
        weekday: Math.min(6, Math.max(0, Number(form.weekday) || 0)),
        month_day: 15,
      }
    case 'monthly_day':
      return {
        schedule_kind: 'monthly_day',
        interval_days: 30,
        weekday: null,
        month_day: Math.min(28, Math.max(1, Number(form.monthDay) || 15)),
      }
  }
}

function toBody(form: Form): Partial<HuntBody> {
  return {
    title: form.title.trim(),
    description: form.description.trim(),
    kind: form.kind,
    status: form.status,
    keywords: list(form.keywords),
    include_domains: list(form.include_domains).map((item) => item.toLowerCase()),
    exclude_terms: list(form.exclude_terms),
    geography: form.geography.trim(),
    price_min: form.price_min ? Number(form.price_min) : null,
    price_max: form.price_max ? Number(form.price_max) : null,
    price_currency: form.price_currency.trim(),
    max_age_days: Math.min(365, Math.max(1, Number(form.max_age_days) || 30)),
    want_contacts: form.want_contacts,
    goal_id: form.goal_id || null,
    ...scheduleOf(form),
  }
}

/** Only what the user changed. */
function changes(body: Partial<HuntBody>, before: Partial<HuntBody>): Partial<HuntBody> {
  return Object.fromEntries(
    Object.entries(body).filter(
      ([key, value]) => JSON.stringify(value) !== JSON.stringify(before[key as keyof HuntBody]),
    ),
  )
}

/** Adds or edits a standing search. The questions follow the order a
 * good search needs: what, where, how fresh, what it may cost, when. */
export function HuntModal({ hunt, onClose }: { hunt?: Hunt; onClose: (saved?: Hunt) => void }) {
  const create = useCreateHuntMutation()
  const update = useUpdateHuntMutation()
  const goals = useGoalsQuery()
  const [initial] = useState(() => initialForm(hunt))
  const [form, setForm] = useState(initial)
  const set = (change: Partial<Form>) => setForm((current) => ({ ...current, ...change }))

  const incomplete = !form.title.trim() || !(Number(form.max_age_days) > 0)
  const dirty = JSON.stringify(form) !== JSON.stringify(initial)
  const busy = create.isPending || update.isPending
  const error = create.error ?? update.error

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (incomplete || busy) return
    const body = toBody(form)
    if (hunt) {
      update.mutate(
        { id: hunt.id, body: changes(body, toBody(initial)) },
        { onSuccess: (saved) => onClose(saved) },
      )
    } else {
      create.mutate(body, { onSuccess: (saved) => onClose(saved) })
    }
  }

  return (
    <Modal
      open
      onOpenChange={(open) => !open && onClose()}
      size="wide"
      title={hunt ? 'Edit hunt' : 'Add hunt'}
      dirty={dirty}
      busyLabel={busy ? 'Saving hunt' : undefined}
      footer={
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={() => onClose()}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="hunt-form"
            variant="primary"
            disabled={incomplete || (hunt !== undefined && !dirty)}
          >
            {hunt ? 'Save changes' : 'Add hunt'}
          </Button>
        </div>
      }
    >
      <form
        id="hunt-form"
        onSubmit={handleSubmit}
        className="laptop:grid-cols-[22rem_minmax(0,1fr)] grid gap-x-8 gap-y-5"
      >
        <div className="flex min-w-0 flex-col gap-5">
          <label className="field-label">
            Title
            <Input
              value={form.title}
              onChange={(event) => set({ title: event.target.value })}
              placeholder="Umbraco jobs, remote"
              maxLength={200}
              autoComplete="off"
            />
          </label>
          <label className="field-label">
            What are you hunting?
            <Select
              value={form.kind}
              onChange={(event) => set({ kind: event.target.value as HuntKind })}
            >
              {Object.entries(KIND_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </label>
          {hunt && (
            <div className="field-label">
              <span id="hunt-status-label">Status</span>
              <SegmentedPill
                options={Object.entries(STATUS_LABELS).map(([value, label]) => ({
                  value: value as HuntStatus,
                  label,
                }))}
                value={form.status}
                onChange={(status) => set({ status: status as HuntStatus })}
                ariaLabelledBy="hunt-status-label"
                className="w-full"
              />
            </div>
          )}
          <div className="field-label">
            <span id="hunt-cadence-label">How often should it search?</span>
            <SegmentedPill
              options={PRESETS}
              value={form.preset}
              onChange={(preset) => set({ preset: preset as Preset })}
              ariaLabelledBy="hunt-cadence-label"
              className="w-full"
            />
            {form.preset === 'interval' && (
              <Input
                aria-label="Every how many days"
                type="number"
                min={1}
                max={30}
                value={form.interval}
                onChange={(event) => set({ interval: event.target.value })}
              />
            )}
            {form.preset === 'weekly' && (
              <Select
                aria-label="Weekday"
                value={form.weekday}
                onChange={(event) => set({ weekday: event.target.value })}
              >
                {WEEKDAY_LABELS.map((label, index) => (
                  <option key={label} value={index}>
                    {label}
                  </option>
                ))}
              </Select>
            )}
            {form.preset === 'monthly_day' && (
              <Input
                aria-label="Day of the month"
                type="number"
                min={1}
                max={28}
                value={form.monthDay}
                onChange={(event) => set({ monthDay: event.target.value })}
              />
            )}
            <span className="text-text-muted text-xs font-normal">
              {form.preset === 'once'
                ? 'Runs the coming night and is then done.'
                : 'Searches run only on this schedule. There is no run-now.'}
            </span>
          </div>
          <label className="field-label">
            Goal (optional)
            <Select value={form.goal_id} onChange={(event) => set({ goal_id: event.target.value })}>
              <option value="">No goal</option>
              {(goals.data ?? []).map((goal) => (
                <option key={goal.id} value={goal.id}>
                  {goal.title}
                </option>
              ))}
            </Select>
          </label>
        </div>
        <div className="flex min-w-0 flex-col gap-5">
          <label className="field-label">
            What exactly are you looking for?
            <Textarea
              rows={5}
              className="min-h-32"
              value={form.description}
              maxLength={20000}
              onChange={(event) => set({ description: event.target.value })}
              placeholder="Umbraco developer roles at agencies that need a contractor; senior, remote-friendly, EU hours."
            />
            <span className="text-text-muted text-xs font-normal">
              A pointer works too: a detailed brief in the repository (for example idea.md) — say
              where it is and the agent will read it first.
            </span>
          </label>
          <label className="field-label">
            Keywords (comma-separated)
            <Input
              value={form.keywords}
              onChange={(event) => set({ keywords: event.target.value })}
              placeholder="Umbraco developer, Umbraco CMS, .NET"
              autoComplete="off"
            />
          </label>
          <div className="grid grid-cols-2 gap-4">
            <label className="field-label">
              Geography
              <Input
                value={form.geography}
                onChange={(event) => set({ geography: event.target.value })}
                placeholder="Remote / EU"
                autoComplete="off"
              />
            </label>
            <label className="field-label">
              Only from the last (days)
              <Input
                type="number"
                min={1}
                max={365}
                value={form.max_age_days}
                disabled={form.kind === 'client'}
                onChange={(event) => set({ max_age_days: event.target.value })}
              />
            </label>
          </div>
          <div className="grid grid-cols-3 gap-4">
            <label className="field-label">
              Price from
              <Input
                type="number"
                min={0}
                value={form.price_min}
                onChange={(event) => set({ price_min: event.target.value })}
                placeholder="Optional"
              />
            </label>
            <label className="field-label">
              Price to
              <Input
                type="number"
                min={0}
                value={form.price_max}
                onChange={(event) => set({ price_max: event.target.value })}
                placeholder="Optional"
              />
            </label>
            <label className="field-label">
              Currency
              <Input
                value={form.price_currency}
                onChange={(event) => set({ price_currency: event.target.value })}
                placeholder="BAM / EUR / USD"
                autoComplete="off"
              />
            </label>
          </div>
          <label className="field-label">
            Sources only (domains, comma-separated)
            <Input
              value={form.include_domains}
              onChange={(event) => set({ include_domains: event.target.value })}
              placeholder="linkedin.com, indeed.com"
              autoComplete="off"
            />
          </label>
          <label className="field-label">
            Never match (comma-separated)
            <Input
              value={form.exclude_terms}
              onChange={(event) => set({ exclude_terms: event.target.value })}
              placeholder="onsite, junior"
              autoComplete="off"
            />
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={form.want_contacts}
              onChange={(event) => set({ want_contacts: event.target.checked })}
            />
            Look for public contacts (email, phone, LinkedIn) on the pages found
          </label>
          <p className="text-text-muted text-xs">
            Contacts are recorded only when a page prints them. The agent never guesses an address.
          </p>
        </div>
        {error && (
          <InlineError className="laptop:col-span-2">
            Could not save the hunt ({error.message}).
          </InlineError>
        )}
      </form>
    </Modal>
  )
}
