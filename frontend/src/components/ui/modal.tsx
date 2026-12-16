import { useRef, type ReactNode } from 'react'
import { XIcon } from 'lucide-react'
import { Dialog } from 'radix-ui'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { Button } from '@/components/ui/button'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { cn } from '@/lib/utils'

interface ModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  /** Stays at the bottom while the body scrolls. */
  footer?: ReactNode
  /** While set, the modal is saving: it cannot be closed by anything and
   * shows the CoreLoader overlay with this label. */
  busyLabel?: string
  /** Unsaved changes exist: a click on the backdrop does not close the
   * modal (Escape and the X button still do). */
  dirty?: boolean
  children?: ReactNode
}

/**
 * The one modal (BODY_SPEC 6.4): Radix Dialog over the --overlay backdrop,
 * surface GlassPanel `pop`. Centred and at most 40rem wide / 85% of the
 * height on desktop, with the title and footer pinned and the body
 * scrolling; full-screen below sm. Focus returns to the element that
 * opened it.
 */
export function Modal({
  open,
  onOpenChange,
  title,
  description,
  footer,
  busyLabel,
  dirty = false,
  children,
}: ModalProps) {
  const busy = busyLabel !== undefined
  // Focus returns to the element that opened the modal (usually the card).
  const openerRef = useRef<Element | null>(null)

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        // While saving, nothing closes the modal.
        if (!next && busy) return
        onOpenChange(next)
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay
          data-slot="modal-overlay"
          className="fixed inset-0 z-50 bg-(--overlay) data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0"
        />
        <Dialog.Content
          data-slot="modal-content"
          aria-describedby={undefined}
          className={cn(
            'fixed top-1/2 left-1/2 z-50 flex max-h-[85dvh] w-[min(40rem,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 flex-col data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0',
            'max-sm:top-0 max-sm:left-0 max-sm:h-full max-sm:max-h-full max-sm:w-full max-sm:translate-x-0 max-sm:translate-y-0',
          )}
          onEscapeKeyDown={(event) => {
            if (busy) event.preventDefault()
          }}
          onPointerDownOutside={(event) => {
            if (busy || dirty) event.preventDefault()
          }}
          onInteractOutside={(event) => {
            if (busy) event.preventDefault()
          }}
          onOpenAutoFocus={() => {
            openerRef.current = document.activeElement
          }}
          onCloseAutoFocus={(event) => {
            event.preventDefault()
            if (openerRef.current instanceof HTMLElement) openerRef.current.focus()
          }}
        >
          <GlassPanel
            variant="pop"
            padding="none"
            className="relative flex min-h-0 flex-1 flex-col overflow-hidden max-sm:h-full"
          >
            <div className="flex items-start justify-between gap-3 px-5 pt-5">
              <div className="min-w-0">
                <Dialog.Title className="font-heading text-lg font-semibold text-(--text)">
                  {title}
                </Dialog.Title>
                {description && (
                  <Dialog.Description className="mt-1 text-sm text-(--text-muted)">
                    {description}
                  </Dialog.Description>
                )}
              </div>
              <Dialog.Close asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="-mt-1 shrink-0"
                  aria-label="Close"
                  disabled={busy}
                >
                  <XIcon />
                </Button>
              </Dialog.Close>
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>

            {footer && (
              <div className="border-t border-(--edge) px-5 py-4">{footer}</div>
            )}

            {busyLabel && <CoreLoader label={busyLabel} />}
          </GlassPanel>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
