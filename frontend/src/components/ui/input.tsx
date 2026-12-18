import * as React from "react"
import { cn } from "cn"

// Looks live in the .field component class (styles/components/forms.css).
function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      type={type}
      data-slot="input"
      className={cn("field", className)}
      {...props}
    />
  )
}

export { Input }
