import * as React from "react"
import { cn } from "cn"

// Same .field treatment as Input/Textarea (styles/components/forms.css).
function Select({ className, ...props }: React.ComponentProps<"select">) {
  return (
    <select
      data-slot="select"
      className={cn("field", className)}
      {...props}
    />
  )
}

export { Select }
