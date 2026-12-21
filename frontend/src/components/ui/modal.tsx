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
  /** Blocks closing without the modal's own loader (the content shows its
   * loader, e.g. the Settings forms' Saving/Establishing phases). */
  busy?: boolean
  /** Only the width differs: `default` is for forms and lists (max 60rem),
   * `wide` for content that is both very wide and tall (max 120rem) —
   * workout editor, proposals, agent forms, the Monthly list. */
  size?: 'default' | 'wide'
  /** Unsaved changes exist: a click on the backdrop does not close the
   * modal (Escape and the X button still do). */
  dirty?: boolean
  children?: ReactNode
}

/**
 * The one modal (BODY_SPEC 6.4): Radix Dialog over the --overlay backdrop,
 * surface GlassPanel `pop`. Centred, min(75vw, 60rem) wide or, with
 * `wide`, min(75vw, 120rem). Always as tall as its content, up to 85dvh;
 * then the body scrolls while title and footer stay pinned. Full-screen
 * on phones and tablets. Sits above the chat composer (z-60). Focus returns to the element that opened it.
 */
export function Modal({
  open,
  onOpenChange,
  title,
  description,
  footer,
  busyLabel,
  dirty = false,
  busy: busyProp = false,
  size = 'default',
  children,
}: ModalProps) {
  const busy = busyProp || busyLabel !== undefined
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
          className="data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0 bg-overlay fixed inset-0 z-[70]"
        />
        <Dialog.Content
          data-slot="modal-content"
          aria-describedby={undefined}
          className={cn(
            'data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0 fixed top-1/2 left-1/2 z-[70] flex -translate-x-1/2 -translate-y-1/2 flex-col',
            'max-h-[85dvh]',
            size === 'wide' ? 'w-[min(75vw,120rem)]' : 'w-[min(75vw,60rem)]',
            'max-laptop:top-0 max-laptop:left-0 max-laptop:h-full max-laptop:max-h-full max-laptop:w-full max-laptop:translate-x-0 max-laptop:translate-y-0',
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
            className="max-laptop:h-full max-laptop:rounded-none relative flex min-h-0 flex-1 flex-col overflow-hidden"
          >
            <div className="flex items-start justify-between gap-3 px-5 pt-5">
              <div className="min-w-0">
                <Dialog.Title className="font-heading text-text text-lg font-semibold">
                  {title}
                </Dialog.Title>
                {description && (
                  <Dialog.Description className="text-text-muted mt-1 text-sm">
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

            {footer && <div className="border-edge border-t px-5 py-4">{footer}</div>}

            {busyLabel && <CoreLoader label={busyLabel} />}
          </GlassPanel>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
