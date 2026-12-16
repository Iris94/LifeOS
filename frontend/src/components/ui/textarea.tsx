import * as React from "react"
import { cn } from "cn"

// Same underline-field treatment as Input (see input.tsx). The chat composer
// overrides this to a transparent field inside its card surface.
function Textarea({ className, ...props }: React.ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        "flex field-sizing-content min-h-16 w-full rounded-none border-0 border-b border-(--edge) bg-(--field) px-3 py-2 text-sm text-(--text) transition-colors outline-none placeholder:text-(--text-muted) focus-visible:border-b-2 focus-visible:border-(--gold) disabled:cursor-not-allowed disabled:text-(--text-muted)",
        className
      )}
      {...props}
    />
  )
}

export { Textarea }
