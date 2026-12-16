import { useEffect, useRef, useState, type ComponentProps, type FocusEvent, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'

type ConfirmButtonProps = Omit<ComponentProps<typeof Button>, 'onClick'> & {
  /** Text the button turns into on the first click, asking for confirmation. */
  confirmLabel: string
  /** Runs on the second click, while the confirmation is showing. */
  onConfirm: () => void
  children: ReactNode
}

const CONFIRM_TIMEOUT_MS = 4000

/**
 * A destructive action asked twice, in place: the first click arms the
 * button and swaps its content for `confirmLabel`; the second click runs
 * the action. After 4 s, or when the button loses focus, it goes back to
 * its initial content.
 */
export function ConfirmButton({
  confirmLabel,
  onConfirm,
  children,
  onBlur,
  size,
  'aria-label': ariaLabel,
  ...props
}: ConfirmButtonProps) {
  const [armed, setArmed] = useState(false)
  const timerRef = useRef<number | undefined>(undefined)

  const disarm = () => {
    setArmed(false)
    window.clearTimeout(timerRef.current)
    timerRef.current = undefined
  }

  useEffect(() => () => window.clearTimeout(timerRef.current), [])

  const handleBlur = (event: FocusEvent<HTMLButtonElement>) => {
    disarm()
    onBlur?.(event)
  }

  return (
    <Button
      type="button"
      size={armed ? 'sm' : size}
      onClick={() => {
        if (!armed) {
          setArmed(true)
          window.clearTimeout(timerRef.current)
          timerRef.current = window.setTimeout(() => setArmed(false), CONFIRM_TIMEOUT_MS)
          return
        }
        disarm()
        onConfirm()
      }}
      onBlur={handleBlur}
      aria-label={armed ? confirmLabel : ariaLabel}
      {...props}
    >
      {armed ? confirmLabel : children}
    </Button>
  )
}
