import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { toInputDate } from '@/lib/format'
import { useCreateFoodMutation } from './api'
import { useFollowFoodAnalysis } from './useFoodAnalysis'

type FoodPeriod = 'today' | 'yesterday' | 'last3' | 'custom'

const PERIOD_OPTIONS: { value: FoodPeriod; label: string }[] = [
  { value: 'today', label: 'Today' },
  { value: 'yesterday', label: 'Yesterday' },
  { value: 'last3', label: 'Last 3 days' },
  { value: 'custom', label: 'Custom' },
]

function daysFromToday(offset: number): Date {
  const date = new Date()
  date.setDate(date.getDate() + offset)
  return date
}

function periodRange(
  period: FoodPeriod,
  customFrom: string,
  customTo: string,
): { from: string; to: string } {
  switch (period) {
    case 'yesterday':
      return {
        from: toInputDate(daysFromToday(-1)),
        to: toInputDate(daysFromToday(-1)),
      }
    case 'last3':
      return { from: toInputDate(daysFromToday(-2)), to: toInputDate(daysFromToday(0)) }
    case 'custom':
      return { from: customFrom, to: customTo }
    default:
      return { from: toInputDate(daysFromToday(0)), to: toInputDate(daysFromToday(0)) }
  }
}

/**
 * Writes down what was eaten, as plain text for a chosen period. The text
 * stays in the box until the server confirms the save.
 */
export function FoodPanel() {
  const createMutation = useCreateFoodMutation()
  const followAnalysis = useFollowFoodAnalysis()
  const [text, setText] = useState('')
  const [period, setPeriod] = useState<FoodPeriod>('today')
  const [customFrom, setCustomFrom] = useState(() => toInputDate(daysFromToday(-2)))
  const [customTo, setCustomTo] = useState(() => toInputDate(daysFromToday(0)))
  const [saved, setSaved] = useState(false)

  const range = periodRange(period, customFrom, customTo)
  const customValid =
    period !== 'custom' ||
    (customFrom !== '' &&
      customTo !== '' &&
      customFrom <= customTo &&
      (new Date(customTo).getTime() - new Date(customFrom).getTime()) / 86400000 <= 31)
  const incomplete =
    text.trim() === '' || text.length > 4000 || !customValid || createMutation.isPending

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (incomplete) return
    try {
      const entry = await createMutation.mutateAsync({
        eaten_from: range.from,
        eaten_to: range.to,
        raw_text: text.trim(),
      })
      setText('')
      setPeriod('today')
      setSaved(entry.analysis_status !== 'pending')
      followAnalysis(entry)
    } catch {
      // The error renders below; the typed text stays.
    }
  }

  return (
    <form
      aria-label="Food"
      className="flex flex-col gap-3"
      onSubmit={(event) => void handleSubmit(event)}
    >
      <label className="field-label">
        What did you eat?
        <Textarea
          value={text}
          onChange={(event) => {
            setText(event.target.value)
            setSaved(false)
          }}
          maxLength={4000}
          placeholder="e.g. 2 eggs on toast, coffee; chicken, rice and salad for lunch…"
          className="min-h-32"
        />
      </label>
      <p className="-mt-1 text-right text-xs text-(--text-muted)">
        {text.length.toLocaleString()} / 4,000
      </p>

      <div className="flex flex-wrap items-end gap-3">
        <label className="field-label min-w-40 flex-1">
          Period
          <select
            value={period}
            onChange={(event) => setPeriod(event.target.value as FoodPeriod)}
            className="field"
          >
            {PERIOD_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <Button type="submit" variant="primary" disabled={incomplete}>
          {createMutation.isPending ? 'Saving…' : 'Save'}
        </Button>
      </div>

      {period === 'custom' && (
        <div className="grid grid-cols-2 gap-3">
          <label className="field-label">
            From
            <input
              type="date"
              value={customFrom}
              max={customTo}
              onChange={(event) => setCustomFrom(event.target.value)}
              className="field"
            />
          </label>
          <label className="field-label">
            To
            <input
              type="date"
              min={customFrom}
              value={customTo}
              onChange={(event) => setCustomTo(event.target.value)}
              className="field"
            />
          </label>
        </div>
      )}

      {createMutation.isError && (
        <p role="alert" className="text-sm text-(--gold-text)">
          Could not save the entry ({createMutation.error.message}). Your text is still here.
        </p>
      )}
      {saved && !createMutation.isError && (
        <p role="status" className="text-sm text-(--text-muted)">
          Saved.
        </p>
      )}
    </form>
  )
}
