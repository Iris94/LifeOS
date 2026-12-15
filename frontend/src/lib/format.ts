import { format as formatDateFn } from 'date-fns'

const moneyFormatter = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const numberFormatter = new Intl.NumberFormat('en-US', {
  maximumFractionDigits: 3,
})

const oneDecimalFormatter = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 0,
  maximumFractionDigits: 1,
})

/** BAM amounts are displayed with the local "KM" suffix (spec section 11.3). */
export function formatMoney(value: number, currency = 'BAM'): string {
  const formatted = moneyFormatter.format(value)
  return currency === 'BAM' ? `${formatted} KM` : `${formatted} ${currency}`
}

export function formatNumber(value: number): string {
  return numberFormatter.format(value)
}

export function formatOneDecimal(value: number): string {
  return oneDecimalFormatter.format(value)
}

export function formatPercent(value: number): string {
  return `${formatNumber(Math.round(value))}%`
}

export function formatTime(value: Date | string): string {
  const date = value instanceof Date ? value : new Date(value)
  return formatDateFn(date, 'HH:mm')
}

/** Short date for lists, e.g. "15 Dec". */
export function formatDate(value: Date | string): string {
  const date = value instanceof Date ? value : new Date(value)
  return formatDateFn(date, 'd MMM')
}

/** Long date for the header, e.g. "Tuesday, 15 December". */
export function formatLongDate(value: Date | string): string {
  const date = value instanceof Date ? value : new Date(value)
  return formatDateFn(date, 'EEEE, d MMMM')
}
