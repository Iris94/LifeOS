import { useState, type FormEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { format } from 'date-fns'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Modal } from '@/components/ui/modal'
import { Select } from '@/components/ui/select'
import { Tabs } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import {
  useCategoriesQuery,
  useCreateTransactionMutation,
  useUpdateTransactionMutation,
} from './api'
import { DOMAIN_LABELS, UNSORTED } from './display'
import type { LinkableDomain, Transaction, TransactionPatchBody, TransactionType } from './schemas'
import { InlineError } from '@/components/feedback/InlineError'
import { PROJECTS_KEY, useProjectsQuery } from '@/features/projects/api'

const TYPE_OPTIONS = [
  { value: 'income', label: 'Income' },
  { value: 'expense', label: 'Expense' },
] as const

function helpText(transaction?: Transaction): string {
  if (!transaction) {
    return 'The finance agent picks the category later. Until then it shows as Other, unless this title was sorted before.'
  }
  if (transaction.closes_month) {
    return 'This is what was left of that month. Once you correct it, your amount is the one that counts.'
  }
  if (transaction.type === 'savings') return 'Savings stay your money until you buy something.'
  return 'The agent learns from a corrected category and will not change it back.'
}

/** Add or edit one transaction. The category is missing while adding on
 * purpose: the finance agent sorts them. It can only be corrected on edit. */
export function TransactionModal({
  transaction,
  onClose,
}: {
  transaction?: Transaction
  onClose: () => void
}) {
  const create = useCreateTransactionMutation()
  const update = useUpdateTransactionMutation()
  const categories = useCategoriesQuery()
  const projects = useProjectsQuery()
  const queryClient = useQueryClient()
  const [initial] = useState(() => ({
    type: transaction?.type ?? ('expense' as TransactionType),
    title: transaction?.title ?? '',
    amount: transaction ? String(transaction.amount) : '',
    at: transaction?.at ?? format(new Date(), "yyyy-MM-dd'T'HH:mm"),
    notes: transaction?.notes ?? '',
    category: transaction?.category_id ?? '',
    domain: transaction?.domain ?? '',
    extra_domains: (transaction?.extra_domains ?? []) as LinkableDomain[],
    project: transaction?.project_id ?? '',
  }))
  const [form, setForm] = useState(initial)
  const set = (change: Partial<typeof form>) => setForm((current) => ({ ...current, ...change }))

  const isSavings = initial.type === 'savings'
  const amount = Number(form.amount)
  const incomplete =
    form.title.trim() === '' ||
    form.amount === '' ||
    !Number.isFinite(amount) ||
    (amount <= 0 && !isSavings) ||
    form.at === ''
  const dirty = JSON.stringify(form) !== JSON.stringify(initial)
  const busy = create.isPending || update.isPending
  const error = create.error ?? update.error

  const onSuccess = () => {
    // A project shows what was spent on it.
    void queryClient.invalidateQueries({ queryKey: [PROJECTS_KEY] })
    onClose()
  }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (incomplete || busy) return
    const title = form.title.trim()
    const notes = form.notes.trim()
    if (!transaction) {
      if (form.type === 'savings') return
      create.mutate(
        {
          type: form.type,
          title,
          amount,
          at: form.at,
          notes,
          domain: (form.domain || null) as LinkableDomain | null,
          extra_domains: form.extra_domains.filter((value) => value !== form.domain),
          ...(form.project ? { project_id: form.project } : {}),
        },
        { onSuccess },
      )
      return
    }
    const body: TransactionPatchBody = {}
    if (form.type !== initial.type && form.type !== 'savings') body.type = form.type
    if (title !== initial.title) body.title = title
    if (amount !== transaction.amount) body.amount = amount
    if (form.at !== initial.at) body.at = form.at
    if (notes !== initial.notes) body.notes = notes
    if (form.category !== initial.category) body.category_id = form.category || null
    if (form.domain !== initial.domain) body.domain = (form.domain || null) as LinkableDomain | null
    const extraDomains = form.extra_domains.filter((value) => value !== form.domain)
    if (JSON.stringify(extraDomains) !== JSON.stringify(initial.extra_domains)) {
      body.extra_domains = extraDomains
    }
    if (form.project !== initial.project) body.project_id = form.project || null
    update.mutate({ id: transaction.id, body }, { onSuccess })
  }

  return (
    <Modal
      open
      onOpenChange={(open) => !open && onClose()}
      title={transaction ? 'Edit transaction' : 'Manual entry'}
      dirty={dirty}
      busyLabel={busy ? 'Saving transaction' : undefined}
      footer={
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="transaction-form"
            variant="primary"
            disabled={incomplete || (transaction !== undefined && !dirty)}
          >
            {transaction ? 'Save changes' : 'Add transaction'}
          </Button>
        </div>
      }
    >
      <form id="transaction-form" onSubmit={handleSubmit} className="laptop:grid-cols-2 grid gap-4">
        {!isSavings && !transaction?.monthly_id && (
          <Tabs<TransactionType>
            options={TYPE_OPTIONS}
            value={form.type}
            // Categories belong to a type, so the old choice no longer fits.
            onChange={(type) => set({ type, category: '' })}
            ariaLabel="Income or expense"
            className="laptop:col-span-2 mb-0"
          />
        )}
        <label className="field-label">
          Title
          <Input
            value={form.title}
            onChange={(event) => set({ title: event.target.value })}
            placeholder="Bingo"
            maxLength={160}
            autoComplete="off"
          />
        </label>
        <label className="field-label">
          Amount (KM)
          <Input
            type="number"
            min={isSavings ? undefined : '0.01'}
            step="0.01"
            value={form.amount}
            onChange={(event) => set({ amount: event.target.value })}
            placeholder="42.50"
          />
        </label>
        <label className="field-label">
          Date and time
          <Input
            type="datetime-local"
            value={form.at}
            disabled={Boolean(transaction?.closes_month)}
            onChange={(event) => set({ at: event.target.value })}
          />
        </label>
        <label className="field-label">
          Domain tag (optional)
          <Select
            value={form.domain}
            onChange={(event) => set({ domain: event.target.value, project: '' })}
          >
            <option value="">No domain</option>
            {Object.entries(DOMAIN_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </label>
        {(form.domain === 'projects' || form.project) && (
          <label className="field-label">
            Which project (optional)
            <Select value={form.project} onChange={(event) => set({ project: event.target.value })}>
              <option value="">No single project</option>
              {(projects.data ?? []).map((project) => (
                <option key={project.id} value={project.id}>
                  {project.title}
                </option>
              ))}
            </Select>
          </label>
        )}
        <fieldset className="field-label">
          <span>Also visible in (optional)</span>
          <span className="flex flex-wrap gap-2">
            {Object.entries(DOMAIN_LABELS)
              .filter(([value]) => value !== form.domain)
              .map(([value, label]) => (
                <label key={value} className="flex items-center gap-1">
                  <input
                    type="checkbox"
                    checked={form.extra_domains.includes(value as LinkableDomain)}
                    onChange={(event) =>
                      set({
                        extra_domains: event.target.checked
                          ? [...form.extra_domains, value as LinkableDomain]
                          : form.extra_domains.filter((item) => item !== value),
                      })
                    }
                  />
                  {label}
                </label>
              ))}
          </span>
        </fieldset>
        {transaction && !isSavings && (
          <label className="field-label">
            Category
            <Select
              value={form.category}
              onChange={(event) => set({ category: event.target.value })}
            >
              <option value="">{UNSORTED}</option>
              {categories.data
                ?.filter((category) => category.type === form.type)
                .map((category) => (
                  <option key={category.id} value={category.id}>
                    {category.name}
                  </option>
                ))}
            </Select>
          </label>
        )}
        <label className="field-label laptop:col-span-2">
          Notes
          <Textarea
            rows={4}
            value={form.notes}
            maxLength={4000}
            onChange={(event) => set({ notes: event.target.value })}
            placeholder="Anything that helps the agent understand this"
          />
        </label>
        <p className="text-text-muted laptop:col-span-2 text-xs">{helpText(transaction)}</p>
        {error && (
          <InlineError className="laptop:col-span-2">
            Could not save it ({error.message}).
          </InlineError>
        )}
      </form>
    </Modal>
  )
}
