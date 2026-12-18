import { useState, type FormEvent } from 'react'

import { InlineError } from '@/components/feedback/InlineError'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import { toInputDate } from '@/lib/format'
import { openClarification } from '@/features/dashboard/clarification'
import { useCreateDomainEntryMutation, useLinksQuery } from './api'
import type { LinkableDomain } from './schemas'

type EntryType = 'income' | 'expense' | 'savings'
type EntryKind = 'planned' | 'subscription' | 'recurring'

const TYPE_OPTIONS: { value: EntryType; label: string }[] = [
  { value: 'expense', label: 'Expense' },
  { value: 'income', label: 'Income' },
  { value: 'savings', label: 'Savings' },
]

const KIND_OPTIONS: { value: EntryKind; label: string }[] = [
  { value: 'planned', label: 'One-time' },
  { value: 'subscription', label: 'Subscription' },
  { value: 'recurring', label: 'Recurring' },
]

/**
 * The finance form shown inside a connected domain (Body, Car, Goals,
 * Schedule). Renders nothing while the domain is not connected in
 * Finances; entries land in the one finance table through the domain
 * entry endpoint, with this domain as their tag.
 */
export function DomainFinanceForm({ domain }: { domain: LinkableDomain }) {
  const linksQuery = useLinksQuery()
  const createEntry = useCreateDomainEntryMutation()
  const [type, setType] = useState<EntryType>('expense')
  const [kind, setKind] = useState<EntryKind>('planned')
  const [title, setTitle] = useState('')
  const [amount, setAmount] = useState('')
  const [onDate, setOnDate] = useState(() => toInputDate(new Date()))
  const [notes, setNotes] = useState('')

  const connected = (linksQuery.data ?? []).some(
    (link) => link.domain === domain && link.connected,
  )
  if (!connected) return null

  const incomplete = !title.trim() || !(Number.parseFloat(amount) > 0)

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (incomplete || createEntry.isPending) return
    try {
      const created = await createEntry.mutateAsync({
        domain,
        type,
        title: title.trim(),
        amount: Number.parseFloat(amount),
        kind: type === 'savings' ? 'planned' : kind,
        on_date: onDate,
        notes: notes.trim(),
      })
      setTitle('')
      setAmount('')
      setNotes('')
      setOnDate(toInputDate(new Date()))
      if (created.clarification) openClarification(created.clarification)
    } catch {
      // The mutation error renders below the form.
    }
  }

  return (
    <PageSection title="Finances" className="col-span-12">
      <form onSubmit={(event) => void handleSubmit(event)} aria-label="Add a finance entry">
        <fieldset disabled={createEntry.isPending} className="flex flex-col gap-4">
          <div className="flex flex-wrap gap-x-6 gap-y-3">
            <Tabs<EntryType>
              options={TYPE_OPTIONS}
              value={type}
              onChange={(value) => {
                setType(value)
                if (value === 'savings') setKind('planned')
              }}
              ariaLabel="Income, expense or savings"
            />
            {type !== 'savings' && (
              <Tabs<EntryKind>
                options={KIND_OPTIONS}
                value={kind}
                onChange={setKind}
                ariaLabel="How it repeats"
              />
            )}
          </div>
          <div className="grid grid-cols-1 gap-4 laptop:grid-cols-4">
            <label className="field-label">
              Title
              <Input
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                placeholder={domain === 'car' ? 'Registration' : domain === 'body' ? 'Gym membership' : 'Title'}
                autoComplete="off"
              />
            </label>
            <label className="field-label">
              Amount (KM)
              <Input
                type="number"
                min={0}
                step="0.01"
                value={amount}
                onChange={(event) => setAmount(event.target.value)}
                placeholder="50.00"
              />
            </label>
            <label className="field-label">
              Date
              <Input type="date" value={onDate} onChange={(event) => setOnDate(event.target.value)} />
            </label>
            <div className="flex items-end">
              <Button type="submit" variant="primary" disabled={incomplete || createEntry.isPending}>
                Add to Finances
              </Button>
            </div>
          </div>
          <label className="field-label">
            Notes for the agent (optional)
            <Textarea
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              placeholder="Anything that helps the agent understand this"
              rows={2}
            />
          </label>
          {createEntry.isError && (
            <InlineError>Could not add it to Finances ({createEntry.error.message}).</InlineError>
          )}
        </fieldset>
      </form>
    </PageSection>
  )
}
