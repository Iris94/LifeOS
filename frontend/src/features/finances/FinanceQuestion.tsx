import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { useCategoriesQuery } from './api'
import { money } from './display'
import {
  questionSchema,
  type FinanceAnswer,
  type GoalSpendChoice,
  type OverdueChoice,
} from './question'

type Answered = (answer: FinanceAnswer | undefined) => void

const NEW_CATEGORY = '__new__'

function CategoryAnswer({
  type,
  suggestion,
  onAnswer,
}: {
  type: 'income' | 'expense'
  suggestion: string
  onAnswer: Answered
}) {
  const categories = useCategoriesQuery()
  const [choice, setChoice] = useState(suggestion)
  const names = (categories.data ?? []).filter((item) => item.type === type).map((i) => i.name)
  const isKnown = names.some((name) => name.toLowerCase() === suggestion.toLowerCase())
  const answer = (name: string) => onAnswer(name.trim() ? { category: name.trim() } : undefined)

  return (
    <div className="grid gap-4 laptop:grid-cols-2">
      <label className="field-label">
        Category
        <Select
          value={choice}
          onChange={(event) => {
            setChoice(event.target.value)
            answer(event.target.value === NEW_CATEGORY ? '' : event.target.value)
          }}
        >
          {!isKnown && <option value={suggestion}>{suggestion} (new)</option>}
          {names.map((name) => (
            // The suggestion keeps its own spelling, so it stays selected.
            <option
              key={name}
              value={name.toLowerCase() === suggestion.toLowerCase() ? suggestion : name}
            >
              {name}
            </option>
          ))}
          <option value={NEW_CATEGORY}>New category…</option>
        </Select>
      </label>
      {choice === NEW_CATEGORY && (
        <label className="field-label">
          Name of the new category
          <Input
            maxLength={64}
            autoFocus
            onChange={(event) => answer(event.target.value)}
          />
        </label>
      )}
    </div>
  )
}

function OverdueAnswer({ isIncome, onAnswer }: { isIncome: boolean; onAnswer: Answered }) {
  const [choice, setChoice] = useState<OverdueChoice | null>(null)
  const options: { value: OverdueChoice; label: string; help: string }[] = isIncome
    ? [
        { value: 'paid', label: 'It arrived', help: 'It counts in the month it was expected.' },
        { value: 'owed', label: 'Still waiting', help: 'It stays expected.' },
        { value: 'skipped', label: 'Not coming', help: 'It counts nowhere.' },
      ]
    : [
        { value: 'paid', label: 'I paid it', help: 'It counts in the month it was due.' },
        { value: 'owed', label: 'I still owe it', help: 'The money stays reserved this month.' },
        { value: 'skipped', label: 'Skipped', help: 'It counts nowhere.' },
      ]
  return (
    <div>
      <div role="group" aria-label="What happened" className="flex flex-wrap gap-2">
        {options.map((option) => (
          <Button
            key={option.value}
            type="button"
            variant={choice === option.value ? 'primary' : 'secondary'}
            aria-pressed={choice === option.value}
            onClick={() => {
              setChoice(option.value)
              onAnswer({ choice: option.value })
            }}
          >
            {option.label}
          </Button>
        ))}
      </div>
      <p className="text-text-muted mt-3 min-h-5 text-sm">
        {options.find((option) => option.value === choice)?.help}
      </p>
    </div>
  )
}

function GoalSpendAnswer({
  question,
  onAnswer,
}: {
  question: { goal_title: string; title: string; amount: number }
  onAnswer: Answered
}) {
  const [choice, setChoice] = useState<GoalSpendChoice | null>(null)
  const options: { value: GoalSpendChoice; help: string }[] = [
    {
      value: 'completed',
      help: 'Marks the goal completed. The expense stays in this month.',
    },
    { value: 'not_yet', help: 'The goal stays open; this expense counts as an expense.' },
  ]
  return (
    <div>
      <p className="text-gold-text text-base font-semibold">{money(question.amount)}</p>
      <p className="text-text mt-2 text-sm">
        “{question.title}” might be for your goal “{question.goal_title}”. Did it finish the goal?
      </p>
      <div role="group" aria-label="Did it finish the goal" className="mt-3 flex flex-wrap gap-2">
        {options.map((option) => (
          <Button
            key={option.value}
            type="button"
            variant={choice === option.value ? 'primary' : 'secondary'}
            aria-pressed={choice === option.value}
            onClick={() => {
              setChoice(option.value)
              onAnswer({ choice: option.value })
            }}
          >
            {option.value === 'completed' ? 'Yes, goal completed' : 'Not yet'}
          </Button>
        ))}
      </div>
      <p className="text-text-muted mt-3 min-h-5 text-sm">
        {options.find((option) => option.value === choice)?.help}
      </p>
    </div>
  )
}

/** The answer field of a finance question. The answer goes up on every
 * change; undefined means it cannot be saved yet. */
export function FinanceQuestion({ payload, onAnswer }: { payload: unknown; onAnswer: Answered }) {
  const question = questionSchema.safeParse(payload).data
  if (!question) return null
  if (question.topic === 'category') {
    return (
      <CategoryAnswer type={question.type} suggestion={question.suggestion} onAnswer={onAnswer} />
    )
  }
  if (question.topic === 'overdue') {
    return (
      <>
        <p className="text-gold-text text-base font-semibold">{money(question.amount)}</p>
        <OverdueAnswer isIncome={question.type === 'income'} onAnswer={onAnswer} />
      </>
    )
  }
  if (question.topic === 'goal_spend') {
    return <GoalSpendAnswer question={question} onAnswer={onAnswer} />
  }
  return (
    <label className="field-label laptop:w-1/2">
      Left of that month (KM)
      <Input
        type="number"
        step="0.01"
        defaultValue={question.amount}
        onChange={(event) => {
          const { value } = event.target
          onAnswer(value === '' ? undefined : { amount: Number(value) })
        }}
      />
    </label>
  )
}
