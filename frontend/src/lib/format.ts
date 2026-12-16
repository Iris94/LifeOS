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

/** Removes emoji (and joiners/variation selectors) from agent-facing text. */
export function stripEmoji(text: string): string {
  return text.replace(EMOJI_RE, '').replace(/\s{2,}/g, ' ').trim()
}
