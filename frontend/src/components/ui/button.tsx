import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "cn"
import { Slot } from "radix-ui"

// Graphite & Gold buttons: solid state tokens only (no translucent gold,
// no brightness filters, no opacity tricks). Primary is solid gold with the
// chamfered .cut-sm corners; secondary is solid --btn-2, the opposite of the
// theme (charcoal by day, platinum at night); chip/icon are quiet surfaces
// with the inset --highlight line. Focus uses the global :focus-visible
// outline (2px --focus, offset 2px) from styles/index.css.
const buttonVariants = cva(
  "group/button inline-flex shrink-0 items-center justify-center border border-transparent bg-clip-padding text-sm whitespace-nowrap transition-colors duration-150 select-none active:not-aria-[haspopup]:translate-y-px disabled:cursor-not-allowed [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        // Alias kept for shadcn-internal compatibility.
        default:
          "cut-sm bg-(--gold) font-semibold text-(--on-gold) shadow-[var(--highlight)] hover:bg-(--gold-hover) disabled:bg-(--secondary) disabled:text-(--text-muted) disabled:shadow-none",
        primary:
          "cut-sm bg-(--gold) font-semibold text-(--on-gold) shadow-[var(--highlight)] hover:bg-(--gold-hover) disabled:bg-(--secondary) disabled:text-(--text-muted) disabled:shadow-none",
        glass:
          "cut-sm bg-(--btn-2) font-medium text-(--on-btn-2) hover:bg-(--btn-2-hover) aria-expanded:bg-(--btn-2-hover) disabled:bg-(--btn-2-off) disabled:text-(--on-btn-2-off)",
        outline:
          "cut-sm bg-(--btn-2) font-medium text-(--on-btn-2) hover:bg-(--btn-2-hover) aria-expanded:bg-(--btn-2-hover) disabled:bg-(--btn-2-off) disabled:text-(--on-btn-2-off)",
        secondary:
          "cut-sm bg-(--btn-2) font-medium text-(--on-btn-2) hover:bg-(--btn-2-hover) aria-expanded:bg-(--btn-2-hover) disabled:bg-(--btn-2-off) disabled:text-(--on-btn-2-off)",
        ghost:
          "bg-transparent font-medium text-(--text) hover:bg-(--secondary-hover) disabled:text-(--text-muted)",
        chip:
          "cut-sm bg-(--secondary) text-[13px] font-medium text-(--text) shadow-[var(--highlight)] hover:bg-(--secondary-hover) disabled:text-(--text-muted)",
        icon:
          "cut-sm bg-(--secondary) text-(--text-muted) shadow-[var(--highlight)] hover:bg-(--secondary-hover) hover:text-(--text) disabled:text-(--text-muted)",
        destructive:
          "cut-sm bg-(--secondary) font-medium text-(--gold-text) shadow-[var(--highlight)] hover:bg-(--secondary-hover) disabled:text-(--text-muted)",
        link:
          "text-(--text) underline-offset-[5px] hover:underline hover:decoration-(--underline) hover:decoration-2",
      },
      size: {
        sm: "h-11 min-h-11 gap-1.5 px-4 has-data-[icon=inline-end]:pr-3 has-data-[icon=inline-start]:pl-3",
        md: "h-11 min-h-11 gap-1.5 px-5 has-data-[icon=inline-end]:pr-4 has-data-[icon=inline-start]:pl-4",
        default:
          "h-11 min-h-11 gap-1.5 px-5 has-data-[icon=inline-end]:pr-4 has-data-[icon=inline-start]:pl-4",
        lg: "h-12 min-h-12 gap-2 px-6 text-base has-data-[icon=inline-end]:pr-5 has-data-[icon=inline-start]:pl-5",
        chip: "h-9 min-h-9 gap-1.5 px-3.5 text-[13px]",
        icon: "size-11 min-h-11",
        // Used by the generated Sheet close button.
        "icon-sm": "size-11 min-h-11",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "md",
    },
  }
)

function Button({
  className,
  variant = "default",
  size = "default",
  asChild = false,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & {
    asChild?: boolean
  }) {
  const Comp = asChild ? Slot.Root : "button"

  return (
    <Comp
      data-slot="button"
      data-variant={variant}
      data-size={size}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
}

export { Button, buttonVariants }
