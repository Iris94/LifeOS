import { Button } from '@/components/ui/button'

/** Desktop paging for tables whose pages come from the server. */
export function Pager({
  page,
  pageCount,
  total,
  noun,
  disabled,
  onPage,
}: {
  page: number
  pageCount: number
  total: number
  /** Singular and plural. */
  noun: [string, string]
  disabled: boolean
  onPage: (page: number) => void
}) {
  return (
    <div className="mt-3 flex items-center justify-between">
      <Button
        type="button"
        variant="secondary"
        size="sm"
        disabled={page === 0 || disabled}
        onClick={() => onPage(page - 1)}
      >
        Previous
      </Button>
      <span className="text-xs text-text-muted" aria-live="polite">
        Page {page + 1} of {pageCount} • {total} {total === 1 ? noun[0] : noun[1]}
      </span>
      <Button
        type="button"
        variant="secondary"
        size="sm"
        disabled={page >= pageCount - 1 || disabled}
        onClick={() => onPage(page + 1)}
      >
        Next
      </Button>
    </div>
  )
}

/** Phone paging: the next 10 cards join the ones already on screen. */
export function LoadMore({ fetching, onLoad }: { fetching: boolean; onLoad: () => void }) {
  return (
    <div className="mt-3 flex justify-center">
      <Button type="button" variant="secondary" size="sm" disabled={fetching} onClick={onLoad}>
        {fetching ? 'Loading…' : 'Load more'}
      </Button>
    </div>
  )
}
