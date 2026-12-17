import { useState, type FormEvent } from 'react'
import { format } from 'date-fns'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Tabs } from '@/components/ui/tabs'
import {
  useCategoriesQuery,
  useCreateTransactionMutation,
  useUpdateTransactionMutation,
} from './api'
import { UNSORTED } from './display'
import type { Transaction, TransactionPatchBody, TransactionType } from './schemas'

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
  const [initial] = useState(() => ({
    type: transaction?.type ?? ('expense' as TransactionType),
    title: transaction?.title ?? '',
    amount: transaction ? String(transaction.amount) : '',
    at: transaction?.at ?? format(new Date(), "yyyy-MM-dd'T'HH:mm"),
    notes: transaction?.notes ?? '',
    category: transaction?.category_id ?? '',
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

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (incomplete || busy) return
    const title = form.title.trim()
    const notes = form.notes.trim()
    if (!transaction) {
      if (form.type === 'savings') return
      create.mutate({ type: form.type, title, amount, at: form.at, notes }, { onSuccess: onClose })
      return
    }
    const body: TransactionPatchBody = {}
    if (form.type !== initial.type && form.type !== 'savings') body.type = form.type
    if (title !== initial.title) body.title = title
    if (amount !== transaction.amount) body.amount = amount
    if (form.at !== initial.at) body.at = form.at
    if (notes !== initial.notes) body.notes = notes
    if (form.category !== initial.category) body.category_id = form.category || null
    update.mutate({ id: transaction.id, body }, { onSuccess: onClose })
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
      <form id="transaction-form" onSubmit={handleSubmit} className="grid gap-4 laptop:grid-cols-2">
        {!isSavings && !transaction?.monthly_id && (
          <Tabs<TransactionType>
            options={TYPE_OPTIONS}
            value={form.type}
            // Categories belong to a type, so the old choice no longer fits.
            onChange={(type) => set({ type, category: '' })}
            ariaLabel="Income or expense"
            className="mb-0 laptop:col-span-2"
          />
        )}
        <label className="field-label">
          Title
          <input
            className="field"
            value={form.title}
            onChange={(event) => set({ title: event.target.value })}
            placeholder="Bingo"
            maxLength={160}
            autoComplete="off"
          />
        </label>
        <label className="field-label">
          Amount (KM)
          <input
            className="field"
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
          <input
            className="field"
            type="datetime-local"
            value={form.at}
            disabled={Boolean(transaction?.closes_month)}
            onChange={(event) => set({ at: event.target.value })}
          />
        </label>
        {transaction && !isSavings && (
          <label className="field-label">
            Category
            <select
              className="field"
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
            </select>
          </label>
        )}
        <label className="field-label laptop:col-span-2">
          Notes
          <textarea
            className="field"
            rows={4}
            value={form.notes}
            maxLength={4000}
            onChange={(event) => set({ notes: event.target.value })}
            placeholder="Anything that helps the agent understand this"
          />
        </label>
        <p className="text-text-muted text-xs laptop:col-span-2">{helpText(transaction)}</p>
        {error && (
          <p role="alert" className="text-gold-text text-sm laptop:col-span-2">
            Could not save it ({error.message}).
          </p>
        )}
      </form>
    </Modal>
  )
}
