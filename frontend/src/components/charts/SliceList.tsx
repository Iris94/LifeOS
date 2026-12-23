import { EXPECTED_OPACITY, type Slice } from './types'

const MAX_ROWS = 8

export function Dot({ color, expected }: { color: string; expected?: boolean }) {
  return (
    <span
      aria-hidden="true"
      className="inline-block size-2.5 shrink-0 rounded-full"
      style={{ backgroundColor: color, opacity: expected ? EXPECTED_OPACITY : 1 }}
    />
  )
}

interface SliceListProps {
  slices: readonly Slice[]
  /** The whole the shares are counted from. */
  total: number
  formatValue: (value: number) => string
  /** Names the list and shows its sum, when a chart has several lists. */
  title?: string
  /** The hue of the whole list: one dot at its title instead of one per row. */
  hue?: string
  emptyText?: string
}

function share(value: number, total: number): string {
  if (value === 0) return '0%'
  const percent = Math.round((value / total) * 100)
  return percent === 0 ? '<1%' : `${percent}%`
}

/** The readable half of a donut: every amount and share, so colour is
 * never the only way to tell the slices apart. */
export function SliceList({ slices, total, formatValue, title, hue, emptyText }: SliceListProps) {
  const sum = (rows: readonly Slice[]) => rows.reduce((value, slice) => value + slice.value, 0)
  const rest = slices.slice(MAX_ROWS)
  return (
    <section aria-label={title} className="min-w-0">
      {title && (
        <div className="border-edge flex items-baseline justify-between gap-3 border-b pb-2">
          <h3 className="section-label flex items-center gap-3">
            {hue && <Dot color={hue} />}
            {title}
          </h3>
          <span className="text-text-muted text-sm whitespace-nowrap tabular-nums">
            {formatValue(sum(slices))}
          </span>
        </div>
      )}
      {slices.length === 0 && <p className="text-text-muted py-2.5 text-sm">{emptyText}</p>}
      <ul>
        {slices.slice(0, MAX_ROWS).map((slice) => (
          <li
            key={slice.key}
            className="border-edge flex items-center gap-3 border-b py-2.5 text-sm last:border-b-0"
          >
            {!hue && <Dot color={slice.color} expected={slice.expected} />}
            <span className="text-text min-w-0 flex-1">
              {/* The space lets a long tag wrap instead of running into the amount. */}
              {slice.label}{' '}
              {slice.tag && <span className="text-text-muted text-xs">{slice.tag}</span>}
            </span>
            <span className="text-text font-semibold whitespace-nowrap tabular-nums">
              {formatValue(slice.value)}
            </span>
            <span className="text-text-muted w-10 text-right tabular-nums">
              {share(slice.value, total)}
            </span>
          </li>
        ))}
      </ul>
      {rest.length > 0 && (
        <p className="text-text-muted py-2.5 text-sm">
          {rest.length} more, {formatValue(sum(rest))}
        </p>
      )}
    </section>
  )
}
