import { ArrowRight } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

interface SectionHeaderProps {
  title: string
  action?: { label: string; href: string }
  className?: string
}

export function SectionHeader({ title, action, className }: SectionHeaderProps) {
  return (
    <div className={cn('mb-4 flex items-center justify-between gap-4', className)}>
      <h2 className="text-lg font-semibold text-(--text)">{title}</h2>
      {action && (
        <Button asChild variant="ghost" size="sm" className="min-h-11 text-(--accent-2)">
          <a href={action.href}>
            {action.label}
            <ArrowRight />
          </a>
        </Button>
      )}
    </div>
  )
}
