import { useEffect, useState, type FormEvent } from 'react'

import { InlineError } from '@/components/feedback/InlineError'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { toInputDate } from '@/lib/format'
import { openClarification } from '@/features/dashboard/clarification'
import { useDomainsQuery } from '@/features/settings/api'
import { useCreateGoalMutation, useSetGoalStatusMutation, useUpdateGoalMutation } from './api'
import type { Goal } from './schemas'

interface GoalModalProps {
  goal?: Goal
  /** Extend mode shows only the new-date field and marks the goal extended. */
  extend?: boolean
  onClose?: () => void
  onDirtyChange?: (dirty: boolean) => void
  onPendingChange?: (pending: boolean) => void
  onValidityChange?: (valid: boolean) => void
}

function initialForm(goal?: Goal) {
  return {
    title: goal?.title ?? '',
    text: goal?.text ?? '',
    domain: goal?.domain ?? '',
    extra_domains: goal?.extra_domains ?? [],
    target_date: goal?.target_date ?? toInputDate(new Date()),
    target_amount: goal?.target_amount_bam != null ? String(goal.target_amount_bam) : '',
  }
}

/** Add/edit a goal card, or extend its deadline. Same form everywhere. */
export function GoalModal({
  goal,
  extend = false,
  onClose,
  onDirtyChange,
  onPendingChange,
  onValidityChange,
}: GoalModalProps) {
  const createMutation = useCreateGoalMutation()
  const updateMutation = useUpdateGoalMutation()
  const statusMutation = useSetGoalStatusMutation()
  const domainsQuery = useDomainsQuery()
  const [form, setForm] = useState(() => initialForm(goal))
  const pending = createMutation.isPending || updateMutation.isPending || statusMutation.isPending
  const saveError = createMutation.error ?? updateMutation.error ?? statusMutation.error

  const initialSnapshot = JSON.stringify(initialForm(goal))
  useEffect(() => {
    onDirtyChange?.(JSON.stringify(form) !== initialSnapshot)
  }, [form, initialSnapshot, onDirtyChange])
  useEffect(() => {
    onPendingChange?.(pending)
  }, [pending, onPendingChange])

  const set = (patch: Partial<typeof form>) => setForm((previous) => ({ ...previous, ...patch }))
  const amount = Number.parseFloat(form.target_amount)
  const incomplete =
    !form.target_date ||
    (extend ? Boolean(goal) && form.target_date <= (goal?.target_date ?? '') : !form.title.trim())
  useEffect(() => {
    onValidityChange?.(!incomplete && !pending)
  }, [incomplete, pending, onValidityChange])

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (pending || incomplete) return
    try {
      if (extend && goal) {
        await statusMutation.mutateAsync({
          id: goal.id,
          status: 'extended',
          target_date: form.target_date,
        })
      } else if (goal) {
        await updateMutation.mutateAsync({
          id: goal.id,
          body: {
            title: form.title.trim(),
            text: form.text.trim(),
            domain: form.domain || null,
            extra_domains: form.extra_domains.filter((value) => value !== form.domain),
            target_date: form.target_date,
            target_amount_bam: form.target_amount.trim() ? amount : null,
          },
        })
      } else {
        const created = await createMutation.mutateAsync({
          title: form.title.trim(),
          text: form.text.trim(),
          domain: form.domain || null,
          extra_domains: form.extra_domains.filter((value) => value !== form.domain),
          target_date: form.target_date,
          target_amount_bam: form.target_amount.trim() ? amount : null,
        })
        if (created.clarification) openClarification(created.clarification)
      }
      onClose?.()
    } catch {
      // saveError renders the message; typed values stay.
    }
  }

  return (
    <form
      id="goal-form"
      onSubmit={(event) => void handleSubmit(event)}
      aria-label={extend ? 'Extend goal' : goal ? 'Edit goal' : 'Add goal'}
    >
      <fieldset disabled={pending} className="grid min-w-0 grid-cols-1 gap-4 @md:grid-cols-2">
        {!extend && (
          <>
            <label className="field-label @md:col-span-2">
              Title
              <Input
                value={form.title}
                onChange={(event) => set({ title: event.target.value })}
                placeholder="Buy a laptop"
                autoComplete="off"
              />
            </label>
            <label className="field-label">
              Domain (optional)
              <Select value={form.domain} onChange={(event) => set({ domain: event.target.value })}>
                <option value="">No domain</option>
                {(domainsQuery.data ?? []).map((option) => (
                  <option key={option.key} value={option.key}>
                    {option.label}
                  </option>
                ))}
              </Select>
            </label>
            <fieldset className="field-label">
              <span>Also visible in (optional)</span>
              <span className="flex flex-wrap gap-2">
                {(domainsQuery.data ?? [])
                  .filter((option) => option.key !== form.domain)
                  .map((option) => (
                    <label key={option.key} className="flex items-center gap-1">
                      <input
                        type="checkbox"
                        checked={form.extra_domains.includes(option.key)}
                        onChange={(event) =>
                          set({
                            extra_domains: event.target.checked
                              ? [...form.extra_domains, option.key]
                              : form.extra_domains.filter((item) => item !== option.key),
                          })
                        }
                      />
                      {option.label}
                    </label>
                  ))}
              </span>
            </fieldset>
            <label className="field-label">
              Target amount (KM, optional)
              <Input
                type="number"
                min={0}
                step="0.01"
                value={form.target_amount}
                onChange={(event) => set({ target_amount: event.target.value })}
                placeholder="1800"
              />
            </label>
            <label className="field-label @md:col-span-2">
              Why it matters
              <Textarea
                value={form.text}
                onChange={(event) => set({ text: event.target.value })}
                placeholder="What is this goal for?"
                rows={3}
              />
            </label>
          </>
        )}
        <label className="field-label">
          {extend ? 'New target date' : 'Target date'}
          <Input
            type="date"
            value={form.target_date}
            onChange={(event) => set({ target_date: event.target.value })}
          />
        </label>
        {saveError && (
          <InlineError className="@md:col-span-2">
            Could not save the goal ({saveError.message}).
          </InlineError>
        )}
      </fieldset>
    </form>
  )
}
