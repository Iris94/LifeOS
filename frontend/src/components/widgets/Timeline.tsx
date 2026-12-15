import { cn } from '@/lib/utils'

export interface TimelineItem {
  time: string
  title: string
  status: 'done' | 'current' | 'upcoming'
  meta?: string
}

interface TimelineProps {
  items: TimelineItem[]
  emptyText?: string
  className?: string
}

const DOT_CLASS: Record<TimelineItem['status'], string> = {
  done: 'bg-(--accent-2)',
  current: 'bg-(--accent)',
  upcoming: 'bg-(--text-subtle)',
}

export function Timeline({ items, emptyText = 'Nothing scheduled.', className }: TimelineProps) {
  if (items.length === 0) {
    return <p className={cn('text-sm text-(--text-muted)', className)}>{emptyText}</p>
  }

  return (
    <ol className={className}>
      {items.map((item, index) => {
        const isLast = index === items.length - 1
        return (
          <li key={`${item.time}-${item.title}`} className="flex gap-3">
            <span
              className={cn(
                'w-11 shrink-0 pt-0.5 text-sm',
                item.status === 'current' ? 'font-semibold text-(--accent)' : 'text-(--text-faint)',
              )}
            >
              {item.time}
            </span>
            <span className="flex flex-col items-center self-stretch" aria-hidden="true">
              <span
                className={cn('mt-1.5 size-2.5 shrink-0 rounded-full', DOT_CLASS[item.status])}
              />
              {!isLast &&
                (item.status === 'upcoming' ? (
                  <span className="mt-1 w-px flex-1 border-l border-dashed border-(--text-subtle)" />
                ) : (
                  <span
                    className={cn(
                      'mt-1 w-px flex-1',
                      item.status === 'done' ? 'bg-(--accent-2)' : 'bg-(--accent)',
                    )}
                  />
                ))}
            </span>
            <span className="min-w-0 flex-1 pb-5">
              <span
                className={cn(
                  'block text-[15px]',
                  item.status === 'upcoming' ? 'text-(--text-muted)' : 'font-medium text-(--text)',
                )}
              >
                {item.title}
              </span>
              {item.meta && (
                <span className="block text-[13px] text-(--text-faint)">{item.meta}</span>
              )}
            </span>
          </li>
        )
      })}
    </ol>
  )
}
