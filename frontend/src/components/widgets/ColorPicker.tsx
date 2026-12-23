import { useId } from 'react'
import { X } from 'lucide-react'

import { cn } from '@/lib/utils'
import type { PaletteOption } from './palette'

interface ColorPickerProps<K extends string> {
  options: PaletteOption<K>[]
  value: K | null
  onChange: (value: K | null) => void
  /** What an empty choice means. */
  emptyLabel?: string
}

/** The one picker for identity colours: agents, workouts and projects. */
export function ColorPicker<K extends string>({
  options,
  value,
  onChange,
  emptyLabel = 'No color',
}: ColorPickerProps<K>) {
  const labelId = useId()
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-text text-[13px] font-medium" id={labelId}>
        Color
      </span>
      <div role="group" aria-labelledby={labelId} className="flex flex-wrap gap-2">
        <button
          type="button"
          aria-label={emptyLabel}
          aria-pressed={value === null}
          title={emptyLabel}
          onClick={() => onChange(null)}
          className={cn(
            'border-edge bg-secondary text-text-muted hover:bg-secondary-hover flex size-7 items-center justify-center rounded-full border transition-colors',
            value === null && 'outline-gold outline-2 outline-offset-2',
          )}
        >
          <X aria-hidden="true" className="size-3.5" />
        </button>
        {options.map((option) => {
          const pressed = value === option.key
          return (
            <button
              key={option.key}
              type="button"
              aria-label={option.label}
              aria-pressed={pressed}
              title={option.label}
              onClick={() => onChange(pressed ? null : option.key)}
              style={{ backgroundColor: option.value }}
              className={cn(
                'size-7 rounded-full transition-transform hover:scale-105',
                pressed && 'outline-gold outline-2 outline-offset-2',
              )}
            />
          )
        })}
      </div>
    </div>
  )
}
