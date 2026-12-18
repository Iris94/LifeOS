import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { toInputDate } from '@/lib/format'
import { openClarification } from '@/features/dashboard/clarification'
import { useCreateFoodMutation } from './api'
import { useFollowFoodAnalysis } from './useFoodAnalysis'
import { InlineError } from '@/components/feedback/InlineError'

/**
 * Writes down what was eaten today, as plain text. There is no period
 * choice: an entry always covers the current day (eaten_from = eaten_to =
 * today, taken when the entry is saved). The text stays in the box until
 * the server confirms the save, and the body-agent analysis starts there.
 */
export function FoodPanel() {
  const createMutation = useCreateFoodMutation()
  const followAnalysis = useFollowFoodAnalysis()
  const [text, setText] = useState('')
  const [saved, setSaved] = useState(false)

  const incomplete = text.trim() === '' || text.length > 4000 || createMutation.isPending

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (incomplete) return
    const today = toInputDate(new Date())
    try {
      const entry = await createMutation.mutateAsync({
        eaten_from: today,
        eaten_to: today,
        raw_text: text.trim(),
      })
      setText('')
      setSaved(entry.analysis_status !== 'pending')
      if (entry.clarification) openClarification(entry.clarification)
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
      <p className="-mt-1 text-right text-xs text-text-muted">
        {text.length.toLocaleString()} / 4,000
      </p>

      <div className="flex justify-end">
        <Button type="submit" variant="primary" disabled={incomplete}>
          {createMutation.isPending ? 'Saving…' : 'Save'}
        </Button>
      </div>

      {createMutation.isError && (
        <InlineError>
          Could not save the entry ({createMutation.error.message}). Your text is still here.
        </InlineError>
      )}
      {saved && !createMutation.isError && (
        <p role="status" className="text-sm text-text-muted">
          Saved.
        </p>
      )}
    </form>
  )
}
