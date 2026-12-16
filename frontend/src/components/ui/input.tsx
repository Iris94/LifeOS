import * as React from "react"
import { cn } from "cn"

// Looks live in the global .field class (styles/index.css).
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
