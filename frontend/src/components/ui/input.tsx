import * as React from "react"
import { cn } from "cn"

// Underline field: --field background, no box border, 1px --edge bottom line
// that becomes a 2px solid gold line on focus (no glow ring around the box).
function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      type={type}
      data-slot="input"
      className={cn(
        "h-10 w-full min-w-0 rounded-none border-0 border-b border-(--edge) bg-(--field) px-3 text-sm text-(--text) transition-colors outline-none placeholder:text-(--text-muted) focus-visible:border-b-2 focus-visible:border-(--gold) disabled:cursor-not-allowed disabled:text-(--text-muted) aria-invalid:border-(--gold-text)",
        className
      )}
      {...props}
    />
  )
}

export { Input }
