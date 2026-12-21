import * as React from "react"
import { Slot } from "radix-ui"
import { cn } from "cn"

// Button looks live in styles/components/button.css (@layer components,
// built with @apply): .btn is the base, .btn-{variant} the look and
// .btn-{size} the dimensions. This wrapper only maps the variant/size
// props onto those classes; a caller's className still wins, because
// utilities sit in a later layer than components. Focus uses the global
// :focus-visible outline from the base layer.
export type ButtonVariant =
  | "default"
  | "primary"
  | "glass"
  | "outline"
  | "secondary"
  | "ghost"
  | "chip"
  | "icon"
  | "destructive"
  | "link"
  | "selected"

export type ButtonSize = "sm" | "md" | "default" | "lg" | "chip" | "icon" | "icon-sm"

const VARIANT_CLASS: Record<ButtonVariant, string> = {
  // Alias kept for shadcn-internal compatibility.
  default: "btn-default",
  primary: "btn-primary",
  glass: "btn-glass",
  outline: "btn-outline",
  secondary: "btn-secondary",
  ghost: "btn-ghost",
  chip: "btn-chip",
  icon: "btn-icon",
  destructive: "btn-destructive",
  link: "btn-link",
  selected: "btn-selected",
}

const SIZE_CLASS: Record<ButtonSize, string> = {
  sm: "btn-sm",
  md: "btn-md",
  default: "btn-size-default",
  lg: "btn-lg",
  chip: "btn-chip-size",
  icon: "btn-icon-size",
  "icon-sm": "btn-icon-size",
}

function Button({
  className,
  variant = "default",
  size = "default",
  asChild = false,
  ...props
}: React.ComponentProps<"button"> & {
  variant?: ButtonVariant
  size?: ButtonSize
  asChild?: boolean
}) {
  const Comp = asChild ? Slot.Root : "button"

  return (
    <Comp
      data-slot="button"
      data-variant={variant}
      data-size={size}
      className={cn("btn group/button", VARIANT_CLASS[variant], SIZE_CLASS[size], className)}
      {...props}
    />
  )
}

export { Button }
