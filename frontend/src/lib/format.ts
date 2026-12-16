import { format as formatDateFn } from 'date-fns'

/** Clock time with seconds, e.g. "23:45:12". */
export function formatTimeWithSeconds(value: Date | string): string {
  const date = value instanceof Date ? value : new Date(value)
  return formatDateFn(date, 'HH:mm:ss')
}

/** Clock time without seconds, e.g. "23:45" (header timestamps). */
export function formatTime(value: Date | string): string {
  const date = value instanceof Date ? value : new Date(value)
  return formatDateFn(date, 'HH:mm')
}

/** Long date for the header, e.g. "Tuesday, 15 December". */
export function formatLongDate(value: Date | string): string {
  const date = value instanceof Date ? value : new Date(value)
  return formatDateFn(date, 'EEEE, d MMMM')
}

const EMOJI_RE = /[\u{1f000}-\u{1faff}\u2600-\u27bf\ufe0f\u200d\u20e3]/gu

/** Short date for narrow places, e.g. "Tue, 15 Dec". */
export function formatShortDate(value: Date | string): string {
  const date = value instanceof Date ? value : new Date(value)
  return formatDateFn(date, 'EEE, d MMM')
}

/** "14 Dec" from a YYYY-MM-DD date, read as a local calendar day. */
export function formatDayMonth(isoDate: string): string {
  const [year, month, day] = isoDate.split('-').map(Number)
  return formatDateFn(new Date(year, month - 1, day), 'd MMM')
}

/** Local YYYY-MM-DD for date inputs, e.g. "2026-12-16". */
export function toInputDate(value: Date): string {
  const month = String(value.getMonth() + 1).padStart(2, '0')
  const day = String(value.getDate()).padStart(2, '0')
  return `${value.getFullYear()}-${month}-${day}`
}

/** Removes emoji (and joiners/variation selectors) from agent-facing text. */
export function stripEmoji(text: string): string {
  return text.replace(EMOJI_RE, '').replace(/\s{2,}/g, ' ').trim()
}
