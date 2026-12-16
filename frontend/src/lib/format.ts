import { format as formatDateFn } from 'date-fns'

/** Clock time with seconds, e.g. "23:45:12". */
export function formatTimeWithSeconds(value: Date | string): string {
  const date = value instanceof Date ? value : new Date(value)
  return formatDateFn(date, 'HH:mm:ss')
}

/** Long date for the header, e.g. "Tuesday, 15 December". */
export function formatLongDate(value: Date | string): string {
  const date = value instanceof Date ? value : new Date(value)
  return formatDateFn(date, 'EEEE, d MMMM')
}
