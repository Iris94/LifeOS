import type { LucideIcon } from 'lucide-react'
import { Inbox } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { GlassPanel } from './GlassPanel'

interface EmptyStateProps {
  icon?: LucideIcon
  title: string
  description?: string
  action?: { label: string; href?: string; onClick?: () => void }
  className?: string
}

export function EmptyState({
  icon: Icon = Inbox,
  title,
  description,
  action,
  className,
}: EmptyStateProps) {
  return (
    <GlassPanel
      padding="lg"
      className={cn('flex flex-col items-center gap-3 py-10 text-center', className)}
    >
      <div className="flex size-12 items-center justify-center rounded-full border border-(--glass-border) bg-(--glass-bg) text-(--accent-2)">
        <Icon className="size-6" aria-hidden="true" />
      </div>
      <p className="text-base font-semibold text-(--text)">{title}</p>
      {description && <p className="max-w-sm text-sm text-(--text-muted)">{description}</p>}
      {action &&
        (action.href ? (
          <Button asChild variant="primary" size="sm" className="mt-1">
            <a href={action.href}>{action.label}</a>
          </Button>
        ) : (
          <Button variant="primary" size="sm" className="mt-1" onClick={action.onClick}>
            {action.label}
          </Button>
        ))}
    </GlassPanel>
  )
}
