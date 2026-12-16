import * as React from "react"
import { cn } from "cn"

// Same underline-field treatment as Input (see input.tsx). The chat composer
// overrides this to a transparent field inside its card surface.
function Textarea({ className, ...props }: React.ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn("field", className)}
      {...props}
    />
  )
}

export { Textarea }
