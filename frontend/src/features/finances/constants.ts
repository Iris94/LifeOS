import { hexToRgba } from '@/features/body/workoutAppearance'
import type { CSSProperties } from 'react'
import type { TransactionType } from './schemas'

/**
 * The three transaction types (the frontend enum; the backend mirrors
 * them as a CHECK constraint + Literal). Each type owns one colour,
 * used at ~15% opacity as a gradient wash on chips and charts:
 * expense red, income green, withdrawal blue.
 */
export const TRANSACTION_TYPES: {
  value: TransactionType
  label: string
  color: string
}[] = [
  { value: 'expense', label: 'Expense', color: '#c25b4e' },
  { value: 'income', label: 'Income', color: '#5e9c67' },
  { value: 'atm_withdrawal', label: 'Withdrawal', color: '#4e7fb8' },
]

export const TRANSACTION_TYPE_BY_VALUE = Object.fromEntries(
  TRANSACTION_TYPES.map((type) => [type.value, type]),
) as Record<TransactionType, (typeof TRANSACTION_TYPES)[number]>

/** ~15% colour wash for a type chip/cell in the transactions table. */
export function transactionTypeStyle(type: TransactionType): CSSProperties {
  const color = TRANSACTION_TYPE_BY_VALUE[type].color
  return {
    backgroundImage: `linear-gradient(90deg, ${hexToRgba(color, 0.18)}, ${hexToRgba(color, 0.06)})`,
    color,
  }
}
